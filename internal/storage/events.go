// Package storage provides local immutable scheduling records. One Coordinator
// must exclusively own the root for the entire lifetime of an open Schedule.
package storage

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"unicode/utf8"
)

const scheduleVersion = 1
const manifestName = "ready"

// Schedule is an open, validated journal. Epoch is updated only at startup by
// AdvanceEpoch. No synchronization across processes is provided by this type.
type Schedule struct {
	root   string
	Epoch  uint64
	mu     sync.Mutex
	epochs chainHead
	heads  map[string]chainHead
}

type chainHead struct {
	seq    uint64
	digest string
}

type envelope struct {
	Version int
	Seq     uint64
	Prev    string
	Payload []byte // preserve the original JSON bytes, including numeric literals
}

type manifest struct {
	Version      int
	InitialEpoch uint64
}

// checkedBytes prepends a checksum to the serialized body.
func checkedBytes(body []byte) []byte {
	sum := sha256.Sum256(body)
	return append(sum[:], body...)
}

func readChecked(path string) ([]byte, string, error) {
	st, err := os.Lstat(path)
	if err != nil {
		return nil, "", err
	}
	if !st.Mode().IsRegular() {
		return nil, "", fmt.Errorf("non-regular journal record %s", path)
	}
	raw, err := os.ReadFile(path)
	if err != nil {
		return nil, "", err
	}
	if len(raw) <= sha256.Size {
		return nil, "", fmt.Errorf("truncated journal record %s", path)
	}
	body := raw[sha256.Size:]
	sum := sha256.Sum256(body)
	if !bytes.Equal(sum[:], raw[:sha256.Size]) {
		return nil, "", fmt.Errorf("checksum mismatch %s", path)
	}
	return body, hex.EncodeToString(sum[:]), nil
}

func putBytes(dir, name string, data []byte) error {
	f, err := os.CreateTemp(dir, ".stage-")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	n, err := f.Write(data)
	if err == nil && n != len(data) {
		err = errors.New("short journal write")
	}
	if err == nil {
		err = f.Sync()
	}
	if cerr := f.Close(); err == nil {
		err = cerr
	}
	if err != nil {
		return err
	}
	return publish(f.Name(), filepath.Join(dir, name))
}

func putChecked(dir, name string, v any) error {
	body, err := json.Marshal(v)
	if err != nil {
		return err
	}
	return putBytes(dir, name, checkedBytes(body))
}

func realDir(path string) error {
	st, err := os.Lstat(path)
	if err != nil {
		return err
	}
	if !st.IsDir() {
		return fmt.Errorf("expected directory: %s", path)
	}
	return nil
}

func staged(e os.DirEntry) bool {
	return strings.HasPrefix(e.Name(), ".stage-") && e.Type().IsRegular()
}

func validTaskID(id string) bool {
	b, err := hex.DecodeString(id)
	return err == nil && len(b) == 16 && hex.EncodeToString(b) == id
}

func seqName(seq uint64) string { return fmt.Sprintf("%020d.event", seq) }

// readChain expects sorted canonical filenames 1..n, checks each envelope and
// binds each to the preceding record's digest. A missing whole valid tail is
// indistinguishable from an earlier clean stop and is outside the contract.
func readChain(dir string) ([]json.RawMessage, chainHead, error) {
	var head chainHead
	if err := realDir(dir); err != nil {
		return nil, head, err
	}
	entries, err := os.ReadDir(dir)
	if err != nil {
		return nil, head, err
	}
	var out []json.RawMessage
	for _, e := range entries {
		if staged(e) {
			continue
		}
		next := head.seq + 1
		if next == 0 || e.Name() != seqName(next) {
			return nil, head, fmt.Errorf("non-contiguous journal sequence %s/%s", dir, e.Name())
		}
		body, digest, err := readChecked(filepath.Join(dir, e.Name()))
		if err != nil {
			return nil, head, err
		}
		var env envelope
		if err := json.Unmarshal(body, &env); err != nil || env.Version != scheduleVersion || env.Seq != next || env.Prev != head.digest || !json.Valid(env.Payload) {
			return nil, head, fmt.Errorf("invalid event envelope %s/%s", dir, e.Name())
		}
		out = append(out, json.RawMessage(env.Payload))
		head = chainHead{seq: next, digest: digest}
	}
	return out, head, nil
}

func appendChain(dir string, head chainHead, event json.RawMessage) (chainHead, error) {
	if head.seq == ^uint64(0) {
		return head, errors.New("journal sequence overflow")
	}
	if !json.Valid(event) {
		return head, errors.New("invalid event JSON")
	}
	next := head.seq + 1
	body, err := json.Marshal(envelope{scheduleVersion, next, head.digest, []byte(event)})
	if err != nil {
		return head, err
	}
	if err := putBytes(dir, seqName(next), checkedBytes(body)); err != nil {
		return head, err
	}
	sum := sha256.Sum256(body)
	return chainHead{seq: next, digest: hex.EncodeToString(sum[:])}, nil
}

// Migrate creates a new root. The old service must be stopped before calling.
// No source record is altered and a failed/interrupted migration leaves an
// unusable destination without a ready marker; callers choose a fresh path.
func Migrate(src, dst string) error {
	if dst == "" {
		return errors.New("destination is required")
	}
	var expected map[string]Record
	if src != "" {
		if err := realDir(src); err != nil {
			return err
		}
		// Avoid changing the old journal even when the proposed destination
		// is beneath it via an explicitly resolved ancestor.
		sourceAbs, err := physicalDir(src)
		if err != nil {
			return err
		}
		parentAbs, err := physicalDir(filepath.Dir(dst))
		if err != nil {
			return err
		}
		targetAbs := filepath.Join(parentAbs, filepath.Base(dst))
		if strings.EqualFold(filepath.VolumeName(sourceAbs), filepath.VolumeName(targetAbs)) {
			rel, err := filepath.Rel(sourceAbs, targetAbs)
			if err != nil {
				return err
			}
			if rel != ".." && !strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
				return errors.New("destination must be outside the source directory")
			}
		}
		expected, err = readCreationRecords(src)
		if err != nil {
			return err
		}
	}
	// Mkdir deliberately fails if destination already exists.
	if err := os.Mkdir(dst, 0700); err != nil {
		return err
	}
	for _, name := range []string{"tasks", "epochs", "events"} {
		if err := os.Mkdir(filepath.Join(dst, name), 0700); err != nil {
			return err
		}
	}
	tasks := filepath.Join(dst, "tasks")
	for _, r := range expected {
		name := filename(r.Key)
		raw, err := os.ReadFile(filepath.Join(src, name))
		if err != nil {
			return err
		}
		if err := putBytes(tasks, name, raw); err != nil {
			return err
		}
	}
	actual, err := readCreationRecords(tasks)
	if err != nil {
		return err
	}
	if len(expected) != len(actual) {
		return errors.New("migration task count mismatch")
	}
	for key, r := range expected {
		got := actual[key]
		if r.ID != got.ID || !bytes.Equal(r.Payload, got.Payload) {
			return fmt.Errorf("migration record mismatch %s", r.ID)
		}
	}
	return putChecked(dst, manifestName, manifest{Version: scheduleVersion, InitialEpoch: 0})
}

func physicalDir(path string) (string, error) {
	abs, err := filepath.Abs(path)
	if err != nil {
		return "", err
	}
	return filepath.EvalSymlinks(abs)
}

func readCreationRecords(dir string) (map[string]Record, error) {
	entries, err := os.ReadDir(dir)
	if err != nil {
		return nil, err
	}
	for _, e := range entries {
		if strings.HasPrefix(e.Name(), ".stage-") && !staged(e) {
			return nil, fmt.Errorf("invalid staging entry %s", e.Name())
		}
	}
	out := map[string]Record{}
	ids := map[string]bool{}
	_, err = Open(dir, func(r Record) error {
		if !validTaskID(r.ID) || len(r.Key) < 1 || len(r.Key) > 128 || !utf8.ValidString(r.Key) || !json.Valid(r.Payload) {
			return errors.New("invalid creation identity or payload")
		}
		if ids[r.ID] {
			return errors.New("duplicate task ID")
		}
		ids[r.ID] = true
		out[r.Key] = r
		return nil
	})
	return out, err
}

// OpenSchedule never creates missing directories. It validates the ready
// marker, complete root structure, creation records, all chains and orphans.
func OpenSchedule(root string) (*Schedule, error) {
	if err := realDir(root); err != nil {
		return nil, err
	}
	body, _, err := readChecked(filepath.Join(root, manifestName))
	if err != nil {
		return nil, fmt.Errorf("schedule is not ready: %w", err)
	}
	var m manifest
	if json.Unmarshal(body, &m) != nil || m.Version != scheduleVersion || m.InitialEpoch != 0 {
		return nil, errors.New("unsupported schedule manifest")
	}
	entries, err := os.ReadDir(root)
	if err != nil {
		return nil, err
	}
	for _, e := range entries {
		if staged(e) {
			continue
		}
		switch e.Name() {
		case "tasks", "epochs", "events":
			if !e.IsDir() {
				return nil, fmt.Errorf("invalid schedule directory %s", e.Name())
			}
		case manifestName:
			if !e.Type().IsRegular() {
				return nil, errors.New("invalid ready marker")
			}
		default:
			return nil, fmt.Errorf("unexpected schedule root entry %s", e.Name())
		}
	}
	for _, name := range []string{"tasks", "epochs", "events"} {
		if err := realDir(filepath.Join(root, name)); err != nil {
			return nil, err
		}
	}
	records, err := readCreationRecords(filepath.Join(root, "tasks"))
	if err != nil {
		return nil, err
	}
	ids := map[string]bool{}
	for _, r := range records {
		ids[r.ID] = true
	}
	epochs, head, err := readChain(filepath.Join(root, "epochs"))
	if err != nil {
		return nil, err
	}
	for i, raw := range epochs {
		var epoch uint64
		if json.Unmarshal(raw, &epoch) != nil || epoch != uint64(i)+1 {
			return nil, errors.New("invalid epoch sequence")
		}
	}
	s := &Schedule{root: root, Epoch: head.seq, epochs: head, heads: make(map[string]chainHead)}
	eventIDs, err := s.EventTaskIDs()
	if err != nil {
		return nil, err
	}
	for _, id := range eventIDs {
		if !ids[id] {
			return nil, fmt.Errorf("orphan event task %s", id)
		}
		_, h, err := readChain(filepath.Join(root, "events", id))
		if err != nil {
			return nil, err
		}
		s.heads[id] = h
	}
	return s, nil
}

func (s *Schedule) TasksDir() string { return filepath.Join(s.root, "tasks") }

func (s *Schedule) EventTaskIDs() ([]string, error) {
	entries, err := os.ReadDir(filepath.Join(s.root, "events"))
	if err != nil {
		return nil, err
	}
	out := make([]string, 0, len(entries))
	for _, e := range entries {
		if staged(e) {
			continue
		}
		if !e.IsDir() || !validTaskID(e.Name()) {
			return nil, fmt.Errorf("invalid event task entry %s", e.Name())
		}
		out = append(out, e.Name())
	}
	sort.Strings(out)
	return out, nil
}

// Events reads the verified history of a task; a task with no event directory
// has no transitions. Domain replay validates transitions separately.
func (s *Schedule) Events(taskID string) ([]json.RawMessage, error) {
	if !validTaskID(taskID) {
		return nil, errors.New("invalid task ID")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	dir := filepath.Join(s.root, "events", taskID)
	if _, err := os.Lstat(dir); os.IsNotExist(err) {
		return nil, nil
	} else if err != nil {
		return nil, err
	}
	out, head, err := readChain(dir)
	if err != nil {
		return nil, err
	}
	if expected, ok := s.heads[taskID]; ok && expected != head {
		return nil, errors.New("journal changed since open")
	}
	return out, nil
}

func (s *Schedule) AdvanceEpoch() (uint64, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.Epoch == ^uint64(0) {
		return 0, errors.New("epoch overflow")
	}
	next := s.Epoch + 1
	raw, err := json.Marshal(next)
	if err != nil {
		return 0, err
	}
	head, err := appendChain(filepath.Join(s.root, "epochs"), s.epochs, raw)
	if err != nil {
		return 0, err
	}
	s.Epoch = next
	s.epochs = head
	return next, nil
}

// Append is called by the single-writer scheduler after domain validation.
// The commit point is publication under the next immutable filename.
func (s *Schedule) Append(taskID string, event json.RawMessage) error {
	if !validTaskID(taskID) {
		return errors.New("invalid task ID")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	dir := filepath.Join(s.root, "events", taskID)
	head, ok := s.heads[taskID]
	if !ok {
		if err := os.Mkdir(dir, 0700); err != nil {
			return err
		}
		// Keep empty head even on append failure so later attempts can use this
		// directory. Coordinator must stop on an ambiguous publication failure.
		s.heads[taskID] = head
	}
	updated, err := appendChain(dir, head, event)
	if err != nil {
		return err
	}
	s.heads[taskID] = updated
	return nil
}
