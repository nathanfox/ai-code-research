package bad

import (
	"math/rand" // want `nondeterministic import "math/rand"`
	"time"      // want `nondeterministic import "time"`
)

func f(m map[string]int, ch chan int) {
	_ = time.Now()
	_ = rand.Int()
	go func() {}() // want `go statement`
	select {       // want `select statement`
	case <-ch:
	}
	for k := range m { // want `range over map`
		_ = k
	}
	for i := range []int{1, 2} { // slices are fine
		_ = i
	}
}
