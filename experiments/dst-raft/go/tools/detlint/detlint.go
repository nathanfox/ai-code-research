// Package detlint is a go/analysis analyzer that keeps simulated code
// deterministic. Run it on the packages inside the simulation boundary:
//
//	go run ./tools/detlint/cmd -test=false ./env/... ./api/... ./raft/... ./kvsm/... ./server/... ./sim/...
//
// It reports:
//   - imports of packages that reach real time, randomness, concurrency, the
//     OS or the network (use env.Env instead)
//   - go statements and select statements (the simulator is single-threaded)
//   - range over a map (Go randomizes map iteration order; iterate
//     slices.Sorted(maps.Keys(m)) instead)
package detlint

import (
	"go/ast"
	"go/types"
	"strconv"

	"golang.org/x/tools/go/analysis"
)

var Analyzer = &analysis.Analyzer{
	Name: "detlint",
	Doc:  "reports nondeterminism inside the simulation boundary",
	Run:  run,
}

var banned = map[string]string{
	"time":         "use Env.Now / Env.SetTimer",
	"math/rand":    "use Env.Rand",
	"math/rand/v2": "use Env.Rand",
	"crypto/rand":  "use Env.Rand",
	"os":           "use Env.Disk",
	"os/exec":      "not allowed in simulated code",
	"io/ioutil":    "use Env.Disk",
	"net":          "use Env.Send",
	"net/http":     "use Env.Send",
	"sync":         "simulated code is single-threaded",
	"sync/atomic":  "simulated code is single-threaded",
	"syscall":      "not allowed in simulated code",
	"runtime":      "not allowed in simulated code",
	"unsafe":       "not allowed in simulated code",
	"hash/maphash": "seeded randomly per process",
}

func run(pass *analysis.Pass) (any, error) {
	for _, file := range pass.Files {
		for _, imp := range file.Imports {
			path, _ := strconv.Unquote(imp.Path.Value)
			if hint, ok := banned[path]; ok {
				pass.Reportf(imp.Pos(), "nondeterministic import %q: %s", path, hint)
			}
		}
		ast.Inspect(file, func(n ast.Node) bool {
			switch n := n.(type) {
			case *ast.GoStmt:
				pass.Reportf(n.Pos(), "go statement: simulated code must be single-threaded")
			case *ast.SelectStmt:
				pass.Reportf(n.Pos(), "select statement: choice between ready cases is random")
			case *ast.RangeStmt:
				if t := pass.TypesInfo.TypeOf(n.X); t != nil {
					if _, ok := t.Underlying().(*types.Map); ok {
						pass.Reportf(n.Pos(), "range over map: iteration order is random; range over slices.Sorted(maps.Keys(m))")
					}
				}
			}
			return true
		})
	}
	return nil, nil
}
