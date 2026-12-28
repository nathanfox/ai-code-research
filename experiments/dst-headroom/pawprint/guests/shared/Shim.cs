// Lets a PawPrint guest compile a Coyote test file from harness/ unchanged.
namespace Microsoft.Coyote.SystematicTesting { public sealed class TestAttribute : Attribute; }
namespace Microsoft.Coyote.Specifications
{
    public sealed class SpecificationFailed(string message) : Exception(message);
    public static class Specification
    {
        public static void Assert(bool condition, string message, params object[] args)
        {
            if (!condition) throw new SpecificationFailed(string.Format(message, args));
        }
    }
}
