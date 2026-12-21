package kv

import (
	"encoding/binary"
	"errors"
	"fmt"
)

// TS is a register timestamp. Timestamps are totally ordered by Counter, then
// Writer. Writer is a random tie-breaker chosen by the coordinator of a Put,
// so two different Puts never share a timestamp.
type TS struct {
	Counter uint64
	Writer  uint64
}

// Less reports whether a is older than b.
func (a TS) Less(b TS) bool {
	if a.Counter != b.Counter {
		return a.Counter < b.Counter
	}
	return a.Writer < b.Writer
}

func (a TS) IsZero() bool { return a.Counter == 0 && a.Writer == 0 }

func (a TS) String() string { return fmt.Sprintf("%d.%x", a.Counter, a.Writer) }

// Message is any message exchanged between clients and nodes.
type Message interface{ isMessage() }

// Client <-> coordinator.
type ClientPut struct {
	OpID  uint64
	Key   string
	Value string
}
type ClientGet struct {
	OpID uint64
	Key  string
}
type ClientPutOK struct {
	OpID uint64
	TS   TS
}
type ClientGetOK struct {
	OpID  uint64
	TS    TS
	Value string
}

// Coordinator <-> replica.
type Query struct {
	ReqID uint64
	Key   string
}
type QueryReply struct {
	ReqID uint64
	TS    TS
	Value string
}
type Store struct {
	ReqID uint64
	Key   string
	TS    TS
	Value string
}
type StoreAck struct {
	ReqID uint64
}

func (ClientPut) isMessage()   {}
func (ClientGet) isMessage()   {}
func (ClientPutOK) isMessage() {}
func (ClientGetOK) isMessage() {}
func (Query) isMessage()       {}
func (QueryReply) isMessage()  {}
func (Store) isMessage()       {}
func (StoreAck) isMessage()    {}

// Timer identifies a timer set by a node.
type Timer struct {
	ReqID uint64
}

// record is what a replica stores for one key.
type record struct {
	ts    TS
	value string
}

func encodeRecord(r record) []byte {
	buf := make([]byte, 16+len(r.value))
	binary.BigEndian.PutUint64(buf[0:8], r.ts.Counter)
	binary.BigEndian.PutUint64(buf[8:16], r.ts.Writer)
	copy(buf[16:], r.value)
	return buf
}

func decodeRecord(b []byte) (record, error) {
	if len(b) < 16 {
		return record{}, errors.New("record too short")
	}
	return record{
		ts: TS{
			Counter: binary.BigEndian.Uint64(b[0:8]),
			Writer:  binary.BigEndian.Uint64(b[8:16]),
		},
		value: string(b[16:]),
	}, nil
}
