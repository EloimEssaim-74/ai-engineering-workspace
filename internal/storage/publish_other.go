//go:build !windows

package storage

import "os"

// Link publishes without replacement; Commit removes the staging name.
func publish(tmp, dst string) error { return os.Link(tmp, dst) }
