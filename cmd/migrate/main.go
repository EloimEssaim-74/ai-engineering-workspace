package main

import (
	"flag"
	"fmt"
	"os"

	"distributed-backend/internal/storage"
)

func main() {
	source := flag.String("src", "", "offline M02 directory; empty creates fresh schedule")
	dest := flag.String("dst", "", "new M03 schedule root (must not exist)")
	flag.Parse()
	if err := storage.Migrate(*source, *dest); err != nil {
		fmt.Fprintln(os.Stderr, "migration:", err)
		os.Exit(1)
	}
	fmt.Println("schedule ready")
}
