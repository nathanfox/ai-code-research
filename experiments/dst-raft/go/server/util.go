package server

import (
	"cmp"
	"maps"
	"slices"
)

// sortedKeys returns m's keys in order. Go randomizes map iteration order,
// so anything that iterates a map and has visible effects must sort first.
func sortedKeys[K cmp.Ordered, V any](m map[K]V) []K {
	return slices.Sorted(maps.Keys(m))
}
