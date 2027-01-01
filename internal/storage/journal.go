// Package storage implements a local, single-coordinator journal of immutable records.
package storage

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

// Record stores the original JSON bytes (base64 on disk), including number spellings.
type Record struct {
	Version int
	Key, ID string
	Payload []byte
}

type Journal struct{ dir string }

func filename(key string) string { return fmt.Sprintf("%x.task", sha256.Sum256([]byte(key))) }

// Open validates all published records before the caller starts serving.
// Staging files left by a killed process have never been published under this name.
func Open(dir string, replay func(Record) error) (*Journal, error) {
	if err := os.MkdirAll(dir, 0700); err != nil {
		return nil, err
	}
	entries, err := os.ReadDir(dir)
	if err != nil {
		return nil, err
	}
	for _, entry := range entries {
		name := entry.Name()
		if strings.HasPrefix(name, ".stage-") {
			continue
		}
		if !entry.Type().IsRegular() || !strings.HasSuffix(name, ".task") {
			return nil, fmt.Errorf("unexpected journal entry %q", name)
		}
		data, err := os.ReadFile(filepath.Join(dir, name))
		if err != nil {
			return nil, err
		}
		if len(data) <= sha256.Size {
			return nil, fmt.Errorf("truncated record %s", name)
		}
		body := data[sha256.Size:]
		digest := sha256.Sum256(body)
		if string(data[:sha256.Size]) != string(digest[:]) {
			return nil, fmt.Errorf("checksum mismatch %s", name)
		}
		var r Record
		if json.Unmarshal(body, &r) != nil || r.Version != 1 || name != filename(r.Key) {
			return nil, fmt.Errorf("invalid record %s", name)
		}
		if err := replay(r); err != nil {
			return nil, fmt.Errorf("replay %s: %w", name, err)
		}
	}
	return &Journal{dir: dir}, nil
}

func (j *Journal) stage(r Record) (string, error) {
	body, err := json.Marshal(r)
	if err != nil {
		return "", err
	}
	sum := sha256.Sum256(body)
	f, err := os.CreateTemp(j.dir, ".stage-")
	if err != nil {
		return "", err
	}
	_, err = f.Write(append(sum[:], body...))
	if err == nil {
		err = f.Sync()
	}
	if closeErr := f.Close(); err == nil {
		err = closeErr
	}
	if err != nil {
		os.Remove(f.Name())
		return "", err
	}
	return f.Name(), nil
}

// Commit publishes without replacing an existing key. Cleanup after publication
// cannot change the outcome.
func (j *Journal) Commit(ctx context.Context, key, id string, payload []byte) error {
	tmp, err := j.stage(Record{Version: 1, Key: key, ID: id, Payload: payload})
	if err != nil {
		return err
	}
	defer os.Remove(tmp)
	if err := ctx.Err(); err != nil {
		return err
	}
	return publish(tmp, filepath.Join(j.dir, filename(key)))
}
