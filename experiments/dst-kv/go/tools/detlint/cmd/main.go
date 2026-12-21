// Command detlint runs the detlint analyzer: go run ./tools/detlint/cmd ./kv/... ./sim/...
package main

import (
	"golang.org/x/tools/go/analysis/singlechecker"

	"dstkv/tools/detlint"
)

func main() { singlechecker.Main(detlint.Analyzer) }
