package detlint_test

import (
	"testing"

	"golang.org/x/tools/go/analysis/analysistest"

	"dstraft/tools/detlint"
)

func TestAnalyzer(t *testing.T) {
	analysistest.Run(t, analysistest.TestData(), detlint.Analyzer, "bad")
}
