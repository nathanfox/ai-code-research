// Keeps code inside the simulation boundary deterministic by turning
// nondeterministic APIs into build errors:
//
//   DET001  real time, randomness, threads/tasks, timers, I/O, network, process state
//   DET002  lock / async / await (simulated code is single-threaded and synchronous)
//   DET003  explicit GetHashCode() / System.HashCode (string hashes are randomized per process)

using System.Collections.Immutable;
using System.Linq;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using Microsoft.CodeAnalysis.Diagnostics;
using Microsoft.CodeAnalysis.Operations;

namespace DstKv.DetLint;

[DiagnosticAnalyzer(LanguageNames.CSharp)]
public sealed class DetLintAnalyzer : DiagnosticAnalyzer
{
    public static readonly DiagnosticDescriptor BannedApi = new(
        "DET001", "Nondeterministic API",
        "'{0}' is nondeterministic: {1}",
        "Determinism", DiagnosticSeverity.Error, isEnabledByDefault: true);

    public static readonly DiagnosticDescriptor Concurrency = new(
        "DET002", "Concurrency in simulated code",
        "'{0}' is not allowed: simulated code is single-threaded and synchronous; use IEnv.SetTimer",
        "Determinism", DiagnosticSeverity.Error, isEnabledByDefault: true);

    public static readonly DiagnosticDescriptor HashCode = new(
        "DET003", "Process-randomized hash code",
        "'{0}' is randomized per process; do not let hash codes influence behavior",
        "Determinism", DiagnosticSeverity.Error, isEnabledByDefault: true);

    public override ImmutableArray<DiagnosticDescriptor> SupportedDiagnostics =>
        ImmutableArray.Create(BannedApi, Concurrency, HashCode);

    // Namespaces whose every member is off limits.
    private static readonly (string Namespace, string Hint)[] BannedNamespaces =
    {
        ("System.Threading", "use IEnv.SetTimer; simulated code is single-threaded"),
        ("System.Timers", "use IEnv.SetTimer"),
        ("System.Net", "use IEnv.Send"),
        ("System.IO", "use IEnv.Disk"),
        ("System.Security.Cryptography", "use IEnv.Rand"),
    };

    // Types whose every member is off limits.
    private static readonly (string Type, string Hint)[] BannedTypes =
    {
        ("System.Random", "use IEnv.Rand"),
        ("System.TimeProvider", "use IEnv.Now / IEnv.SetTimer"),
        ("System.Environment", "process state differs between runs"),
        ("System.GC", "garbage collection timing differs between runs"),
        ("System.Diagnostics.Stopwatch", "use IEnv.Now"),
        ("System.Diagnostics.Process", "process state differs between runs"),
    };

    // Individual members that are off limits.
    private static readonly (string Type, string Member, string Hint)[] BannedMembers =
    {
        ("System.DateTime", "Now", "use IEnv.Now"),
        ("System.DateTime", "UtcNow", "use IEnv.Now"),
        ("System.DateTime", "Today", "use IEnv.Now"),
        ("System.DateTimeOffset", "Now", "use IEnv.Now"),
        ("System.DateTimeOffset", "UtcNow", "use IEnv.Now"),
        ("System.Guid", "NewGuid", "use IEnv.Rand"),
    };

    public override void Initialize(AnalysisContext context)
    {
        context.ConfigureGeneratedCodeAnalysis(GeneratedCodeAnalysisFlags.None);
        context.EnableConcurrentExecution();

        context.RegisterOperationAction(ctx => CheckSymbol(ctx, ((IInvocationOperation)ctx.Operation).TargetMethod), OperationKind.Invocation);
        context.RegisterOperationAction(ctx => CheckSymbol(ctx, ((IPropertyReferenceOperation)ctx.Operation).Property), OperationKind.PropertyReference);
        context.RegisterOperationAction(ctx => CheckSymbol(ctx, ((IFieldReferenceOperation)ctx.Operation).Field), OperationKind.FieldReference);
        context.RegisterOperationAction(ctx => CheckSymbol(ctx, ((IMethodReferenceOperation)ctx.Operation).Method), OperationKind.MethodReference);
        context.RegisterOperationAction(ctx => CheckSymbol(ctx, ((IEventReferenceOperation)ctx.Operation).Event), OperationKind.EventReference);
        context.RegisterOperationAction(ctx =>
        {
            var ctor = ((IObjectCreationOperation)ctx.Operation).Constructor;
            if (ctor != null)
            {
                CheckSymbol(ctx, ctor);
            }
        }, OperationKind.ObjectCreation);

        context.RegisterSyntaxNodeAction(ctx =>
            ctx.ReportDiagnostic(Diagnostic.Create(Concurrency, ctx.Node.GetFirstToken().GetLocation(), "lock")),
            SyntaxKind.LockStatement);
        context.RegisterSyntaxNodeAction(ctx =>
            ctx.ReportDiagnostic(Diagnostic.Create(Concurrency, ctx.Node.GetFirstToken().GetLocation(), "await")),
            SyntaxKind.AwaitExpression);
        context.RegisterSyntaxNodeAction(ctx =>
        {
            var modifiers = ctx.Node switch
            {
                MethodDeclarationSyntax m => m.Modifiers,
                LocalFunctionStatementSyntax f => f.Modifiers,
                AnonymousFunctionExpressionSyntax a => a.Modifiers,
                _ => default,
            };
            var asyncToken = modifiers.FirstOrDefault(t => t.IsKind(SyntaxKind.AsyncKeyword));
            if (asyncToken.IsKind(SyntaxKind.AsyncKeyword))
            {
                ctx.ReportDiagnostic(Diagnostic.Create(Concurrency, asyncToken.GetLocation(), "async"));
            }
        }, SyntaxKind.MethodDeclaration, SyntaxKind.LocalFunctionStatement,
           SyntaxKind.ParenthesizedLambdaExpression, SyntaxKind.SimpleLambdaExpression, SyntaxKind.AnonymousMethodExpression);
    }

    private static void CheckSymbol(OperationAnalysisContext ctx, ISymbol symbol)
    {
        var type = symbol.ContainingType?.OriginalDefinition;
        if (type == null)
        {
            return;
        }
        var typeName = type.ToDisplayString();
        var ns = type.ContainingNamespace?.ToDisplayString() ?? "";
        var display = $"{type.Name}.{symbol.Name}";
        var location = ctx.Operation.Syntax.GetLocation();

        if (symbol.Name == "GetHashCode" || typeName == "System.HashCode")
        {
            ctx.ReportDiagnostic(Diagnostic.Create(HashCode, location, display));
            return;
        }
        foreach (var (bannedNs, hint) in BannedNamespaces)
        {
            if (ns == bannedNs || ns.StartsWith(bannedNs + ".", System.StringComparison.Ordinal))
            {
                ctx.ReportDiagnostic(Diagnostic.Create(BannedApi, location, display, hint));
                return;
            }
        }
        foreach (var (bannedType, hint) in BannedTypes)
        {
            if (typeName == bannedType)
            {
                ctx.ReportDiagnostic(Diagnostic.Create(BannedApi, location, display, hint));
                return;
            }
        }
        foreach (var (bannedType, member, hint) in BannedMembers)
        {
            if (typeName == bannedType && symbol.Name == member)
            {
                ctx.ReportDiagnostic(Diagnostic.Create(BannedApi, location, display, hint));
                return;
            }
        }
    }
}
