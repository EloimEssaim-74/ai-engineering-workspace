package storage

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"testing"
)

func TestPublication(t *testing.T) {
	dir := t.TempDir()
	j, err := Open(dir, nil)
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithCancel(t.Context())
	cancel()
	if err := j.Commit(ctx, "key", "bad", []byte("0")); !errors.Is(err, context.Canceled) {
		t.Fatal(err)
	}
	if err := j.Commit(t.Context(), "key", "first", []byte("1")); err != nil {
		t.Fatal(err)
	}
	if err := j.Commit(t.Context(), "key", "second", []byte("2")); err == nil {
		t.Fatal("overwrote record")
	}
	if err := os.WriteFile(filepath.Join(dir, ".stage-partial"), []byte("{"), 0600); err != nil {
		t.Fatal(err)
	}
	for range 3 {
		count := 0
		_, err := Open(dir, func(r Record) error {
			count++
			if r.ID != "first" || string(r.Payload) != "1" {
				t.Fatal(r)
			}
			return nil
		})
		if err != nil || count != 1 {
			t.Fatalf("count %d, err %v", count, err)
		}
	}
}

func TestCorruption(t *testing.T) {
	for _, mode := range []string{"truncated", "bitflip", "tail"} {
		t.Run(mode, func(t *testing.T) {
			dir := t.TempDir()
			j, err := Open(dir, nil)
			if err != nil {
				t.Fatal(err)
			}
			if err := j.Commit(t.Context(), "key", "one", []byte("1")); err != nil {
				t.Fatal(err)
			}
			name := filepath.Join(dir, filename("key"))
			data, err := os.ReadFile(name)
			if err != nil {
				t.Fatal(err)
			}
			switch mode {
			case "truncated":
				data = data[:7]
			case "bitflip":
				data[len(data)-2] ^= 1
			case "tail":
				data = data[:len(data)-1]
			}
			if err := os.WriteFile(name, data, 0600); err != nil {
				t.Fatal(err)
			}
			if _, err := Open(dir, func(Record) error { t.Fatal("corrupt data exposed"); return nil }); err == nil {
				t.Fatal("accepted corruption")
			} else {
				t.Log(err)
			}
		})
	}
}
