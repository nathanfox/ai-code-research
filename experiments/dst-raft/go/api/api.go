// Package api defines the messages between clients and servers.
//
// Clients identify themselves with a ClientID and number their operations
// with Seq (1, 2, 3, ...), keeping at most one operation outstanding. A
// client retries an operation, with the same Seq, until it gets an answer;
// the store guarantees each Put takes effect exactly once.
package api

// Put sets Key to Value.
type Put struct {
	ClientID uint64
	Seq      uint64
	Key      string
	Value    string
}

// Get reads Key.
type Get struct {
	ClientID uint64
	Seq      uint64
	Key      string
}

// PutOK acknowledges a Put. Version is the log index at which it took effect.
type PutOK struct {
	ClientID uint64
	Seq      uint64
	Version  uint64
}

// GetOK answers a Get. Version is the log index of the Put that wrote Value
// (0 if the key was never written).
type GetOK struct {
	ClientID uint64
	Seq      uint64
	Value    string
	Version  uint64
}

// NotLeader tells the client to try another server. Leader is the server
// believed to be the leader, or -1 if unknown.
type NotLeader struct {
	ClientID uint64
	Seq      uint64
	Leader   int
}
