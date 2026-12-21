// Package server is one replica of the key-value service: it accepts client
// requests, replicates Puts through Raft, applies committed commands to the
// state machine, and serves linearizable Gets with Raft's ReadIndex.
package server

import (
	"dstraft/api"
	"dstraft/env"
	"dstraft/kvsm"
	"dstraft/raft"
)

// Server is single-threaded: the environment never calls Handle or Timer
// concurrently.
type Server struct {
	env  env.Env
	raft *raft.Raft
	kv   *kvsm.Store

	// Puts proposed by this server while leader, by log index.
	puts map[uint64]pendingPut
	// Gets waiting for ReadIndex, by request ID.
	gets   map[uint64]pendingGet
	nextID uint64
}

type pendingPut struct {
	client int // address to answer
	term   uint64
	cmd    kvsm.Command
}

type pendingGet struct {
	client int
	req    api.Get
}

func New(e env.Env) *Server {
	return &Server{env: e}
}

// Start initializes the server, recovering state from disk after a restart.
func (s *Server) Start() {
	s.kv = kvsm.New()
	s.puts = map[uint64]pendingPut{}
	s.gets = map[uint64]pendingGet{}
	s.raft = raft.New(s.env, (*stateMachine)(s))
	s.raft.Start()
}

// Handle processes one incoming message.
func (s *Server) Handle(from int, m any) {
	switch m := m.(type) {
	case api.Put:
		s.onPut(from, m)
	case api.Get:
		s.onGet(from, m)
	default:
		s.raft.Handle(from, m)
	}
}

// Timer processes one timer set through Env.SetTimer.
func (s *Server) Timer(t any) {
	s.raft.Timer(t)
}

func (s *Server) notLeader(to int, clientID, seq uint64) {
	s.env.Send(to, api.NotLeader{ClientID: clientID, Seq: seq, Leader: s.raft.Leader()})
}

func (s *Server) onPut(from int, m api.Put) {
	if !s.raft.IsLeader() {
		s.notLeader(from, m.ClientID, m.Seq)
		return
	}
	// A retry of a Put that has already been applied: answer from the session.
	if sess := s.kv.LastApplied(m.ClientID); m.Seq <= sess.Seq {
		if m.Seq == sess.Seq {
			s.env.Send(from, api.PutOK{ClientID: m.ClientID, Seq: m.Seq, Version: sess.Version})
		}
		return
	}
	cmd := kvsm.Command{ClientID: m.ClientID, Seq: m.Seq, Key: m.Key, Value: m.Value}
	index, term, ok := s.raft.Propose(cmd.Encode())
	if !ok {
		s.notLeader(from, m.ClientID, m.Seq)
		return
	}
	s.puts[index] = pendingPut{client: from, term: term, cmd: cmd}
}

func (s *Server) onGet(from int, m api.Get) {
	s.nextID++
	id := s.nextID
	s.gets[id] = pendingGet{client: from, req: m}
	ok := s.raft.ReadIndex(func() {
		p, ok := s.gets[id]
		if !ok {
			return
		}
		delete(s.gets, id)
		item := s.kv.Get(p.req.Key)
		s.env.Send(p.client, api.GetOK{ClientID: p.req.ClientID, Seq: p.req.Seq, Value: item.Value, Version: item.Version})
	})
	if !ok {
		delete(s.gets, id)
		s.notLeader(from, m.ClientID, m.Seq)
	}
}

// stateMachine adapts Server to raft.StateMachine.
type stateMachine Server

func (sm *stateMachine) Apply(e raft.Entry) {
	s := (*Server)(sm)
	p, waiting := s.puts[e.Index]
	if waiting {
		delete(s.puts, e.Index)
	}
	if e.Command == nil {
		return // no-op
	}
	cmd, err := kvsm.DecodeCommand(e.Command)
	if err != nil {
		s.env.Logf("server %d: undecodable command at %d: %v", s.env.ID(), e.Index, err)
		return
	}
	version := s.kv.Apply(cmd, e.Index)
	// Answer the client only if the entry we proposed is the one that was
	// committed at that index (a new leader may have replaced it).
	if waiting && p.term == e.Term {
		s.env.Send(p.client, api.PutOK{ClientID: cmd.ClientID, Seq: cmd.Seq, Version: version})
	}
}

func (sm *stateMachine) Snapshot() []byte { return (*Server)(sm).kv.Snapshot() }

func (sm *stateMachine) Restore(data []byte) { (*Server)(sm).kv.Restore(data) }

func (sm *stateMachine) LostLeadership() {
	s := (*Server)(sm)
	for _, id := range sortedKeys(s.gets) {
		p := s.gets[id]
		s.notLeader(p.client, p.req.ClientID, p.req.Seq)
	}
	s.gets = map[uint64]pendingGet{}
	s.puts = map[uint64]pendingPut{}
}
