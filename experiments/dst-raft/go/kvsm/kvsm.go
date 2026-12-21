// Package kvsm is the replicated key-value state machine.
//
// Every server applies the same committed commands in the same order, so
// every server's Store goes through the same states. Clients retry Puts
// (with the same ClientID and Seq) until they get an answer, so the same
// Put can be committed more than once; a per-client session table makes
// each Put take effect exactly once. Because duplicate detection decides
// what a command does, the session table is part of the replicated state.
package kvsm

import (
	"encoding/json"
)

// Command is a Put as it appears in the Raft log.
type Command struct {
	ClientID uint64
	Seq      uint64
	Key      string
	Value    string
}

func (c Command) Encode() []byte {
	b, err := json.Marshal(c)
	if err != nil {
		panic(err)
	}
	return b
}

func DecodeCommand(b []byte) (Command, error) {
	var c Command
	err := json.Unmarshal(b, &c)
	return c, err
}

// Item is a stored value and the log index of the Put that wrote it.
type Item struct {
	Value   string
	Version uint64
}

// Session remembers the last Put applied for one client.
type Session struct {
	Seq     uint64 // highest Seq applied
	Version uint64 // log index at which that Put took effect
}

type Store struct {
	data     map[string]Item
	sessions map[uint64]Session
}

func New() *Store {
	return &Store{data: map[string]Item{}, sessions: map[uint64]Session{}}
}

// Apply applies a Put committed at log index `index` and returns the version
// at which it took effect: `index` for a new Put, or the original version
// for a duplicate.
func (s *Store) Apply(c Command, index uint64) uint64 {
	sess := s.sessions[c.ClientID]
	if c.Seq <= sess.Seq {
		return sess.Version // duplicate of a Put already applied
	}
	s.data[c.Key] = Item{Value: c.Value, Version: index}
	s.sessions[c.ClientID] = Session{Seq: c.Seq, Version: index}
	return index
}

// Get returns the current value of key and the version that wrote it.
func (s *Store) Get(key string) Item {
	return s.data[key]
}

// LastApplied returns the session for a client (zero if none).
func (s *Store) LastApplied(clientID uint64) Session {
	return s.sessions[clientID]
}

type snapshot struct {
	Data     map[string]Item
	Sessions map[uint64]Session
}

// Snapshot serializes the full replicated state.
func (s *Store) Snapshot() []byte {
	b, err := json.Marshal(snapshot{Data: s.data, Sessions: s.sessions})
	if err != nil {
		panic(err)
	}
	return b
}

// Restore replaces the state with a snapshot.
func (s *Store) Restore(b []byte) {
	var sn snapshot
	if err := json.Unmarshal(b, &sn); err != nil {
		panic("kvsm: corrupt snapshot: " + err.Error())
	}
	s.data, s.sessions = sn.Data, sn.Sessions
	if s.data == nil {
		s.data = map[string]Item{}
	}
	if s.sessions == nil {
		s.sessions = map[uint64]Session{}
	}
}
