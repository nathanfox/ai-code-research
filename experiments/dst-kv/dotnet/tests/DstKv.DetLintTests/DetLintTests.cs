using System;
using System.Collections.Immutable;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using DstKv.DetLint;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.Diagnostics;
using Xunit;

namespace DstKv.DetLintTests;

public class DetLintTests
{
    private static async Task<string[]> Analyze(string body)
    {
        var source = $$"""
            using System;
            using System.Collections.Generic;
            using System.Threading;
            using System.Threading.Tasks;
            class C
            {
                {{body}}
            }
            """;
        var refs = ((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")!)
            .Split(Path.PathSeparator)
            .Select(p => MetadataReference.CreateFromFile(p));
        var compilation = CSharpCompilation.Create("t", new[] { CSharpSyntaxTree.ParseText(source) }, refs,
            new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary));
        var errors = compilation.GetDiagnostics().Where(d => d.Severity == DiagnosticSeverity.Error).ToList();
        Assert.True(errors.Count == 0, string.Join("\n", errors));
        var diags = await compilation.WithAnalyzers(ImmutableArray.Create<DiagnosticAnalyzer>(new DetLintAnalyzer()))
            .GetAnalyzerDiagnosticsAsync();
        return diags.Select(d => d.Id).ToArray();
    }

    [Theory]
    [InlineData("long F() => DateTime.UtcNow.Ticks;", "DET001")]
    [InlineData("int F() => new Random().Next();", "DET001")]
    [InlineData("int F() => Random.Shared.Next();", "DET001")]
    [InlineData("Guid F() => Guid.NewGuid();", "DET001")]
    [InlineData("void F() => Thread.Sleep(1);", "DET001")]
    [InlineData("void F() => Task.Run(() => { });", "DET001")]
    [InlineData("int F() => Environment.TickCount;", "DET001")]
    [InlineData("void F() => System.IO.File.ReadAllText(\"x\");", "DET001")]
    [InlineData("object g = new(); void F() { lock (g) { } }", "DET002")]
    [InlineData("int F(string s) => s.GetHashCode();", "DET003")]
    public async Task Flags(string body, string id)
    {
        Assert.Contains(id, await Analyze(body));
    }

    [Theory]
    [InlineData("int F(Dictionary<string, int> d) => d.Count;")]
    [InlineData("string F(ulong x) => $\"{x:x}\";")]
    [InlineData("DateTime F(long t) => new DateTime(t);")]
    public async Task Allows(string body)
    {
        Assert.Empty(await Analyze(body));
    }
}
