// pauses <assembly> <Microsoft.Coyote.dll> <type name>...
// Adds a Coyote scheduling point after every call in the given classes, including their nested classes and async methods.
// Coyote only pauses at operations it knows, so it never sees a gap between two calls into the .NET library,
// such as "check a flag, then cancel". Calls it does know get one too, because it only pauses before them. Run it after "coyote rewrite".
using Mono.Cecil;
using Mono.Cecil.Cil;

var resolver = new DefaultAssemblyResolver();
resolver.AddSearchDirectory(Path.GetDirectoryName(Path.GetFullPath(args[0])));
resolver.AddSearchDirectory(Path.GetDirectoryName(typeof(object).Assembly.Location));
using var module = ModuleDefinition.ReadModule(new MemoryStream(File.ReadAllBytes(args[0])), new ReaderParameters { AssemblyResolver = resolver });
using var coyote = ModuleDefinition.ReadModule(args[1]);
var pause = module.ImportReference(coyote.GetType("Microsoft.Coyote.Runtime.SchedulingPoint").Methods.Single(m => m.Name == "Interleave" && m.Parameters.Count == 0));
int count = 0;
void Visit(TypeDefinition type)
{
    foreach (var nested in type.NestedTypes) Visit(nested);
    // Async methods with a pooled builder continue on threads that Coyote doesn't control, where a pause throws.
    if (type.Fields.Any(f => f.FieldType.Name.StartsWith("PoolingAsync"))) return;
    foreach (var method in type.Methods.Where(m => m.HasBody && !m.IsConstructor))
    {
        var il = method.Body.GetILProcessor();
        foreach (var i in method.Body.Instructions.ToArray())
        {
            if (i.OpCode != OpCodes.Call && i.OpCode != OpCodes.Callvirt) continue;
            // After these an async method has already finished or moved on. The test can end while it is paused, which Coyote reports as an error.
            if (((MethodReference)i.Operand).DeclaringType.Name.Contains("MethodBuilder")) continue;
            il.InsertAfter(i, il.Create(OpCodes.Call, pause));
            count++;
        }
        // Short branches can't jump over the added code any more.
        foreach (var i in method.Body.Instructions)
            if (i.OpCode.OperandType == OperandType.ShortInlineBrTarget)
                i.OpCode = i.OpCode == OpCodes.Leave_S ? OpCodes.Leave : (OpCode)typeof(OpCodes).GetField(i.OpCode.Code.ToString()[..^2])!.GetValue(null)!;
    }
}
foreach (var name in args[2..])
{
    var types = module.Types.Where(t => t.Name.Split('`')[0] == name).ToArray(); // several namespaces can use the same name
    if (types.Length == 0) throw new Exception($"no class called {name}");
    foreach (var type in types) Visit(type);
}
module.Write(args[0]);
Console.WriteLine($"{count} pauses added to {string.Join(", ", args[2..])}");
return count > 0 ? 0 : 1;
