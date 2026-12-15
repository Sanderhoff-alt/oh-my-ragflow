package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestDeriveFileFlipsTagsAndDropsLegacyPlusBuild(t *testing.T) {
	src := `//go:build linux && !ee
// +build linux,!ee

// Package demo provides stubs.
package demo

func Hello() string { return "hi" }
`
	item, ok, err := deriveFile("internal/demo/stub.go", []byte(src), nil)
	if err != nil || !ok {
		t.Fatalf("deriveFile failed: ok=%v err=%v", ok, err)
	}
	if item.targetRel != "internal/demo/stub_omh_ee_baseline.go" {
		t.Fatalf("unexpected targetRel: %s", item.targetRel)
	}
	got := string(item.content)
	if !strings.Contains(got, "//go:build linux && ee\n") {
		t.Fatalf("expected flipped go:build tag, got:\n%s", got)
	}
	if strings.Contains(got, "+build") {
		t.Fatalf("expected legacy +build tag removed, got:\n%s", got)
	}
	if !strings.Contains(got, "// Package demo provides stubs.") {
		t.Fatalf("expected package doc comment preserved, got:\n%s", got)
	}
}

func TestDeriveFileStripsOverriddenFuncsAndPrunesUnusedImports(t *testing.T) {
	src := `//go:build !ee

package router

import (
	"fmt"
	_ "net/http/pprof"
	"strings"
	v2pkg "example.com/foo/v2"
)

// SetupEERouter doc should also be removed.
func SetupEERouter() {
	fmt.Println(v2pkg.Name)
}

// KeepMe doc should stay.
func KeepMe(s string) string {
	return strings.ToUpper(s)
}
`
	tramps := map[string]bool{"SetupEERouter": true}
	item, ok, err := deriveFile("internal/router/stub.go", []byte(src), tramps)
	if err != nil || !ok {
		t.Fatalf("deriveFile failed: ok=%v err=%v", ok, err)
	}
	if item.stripped != 1 {
		t.Fatalf("expected stripped=1, got %d", item.stripped)
	}
	got := string(item.content)
	for _, forbidden := range []string{"SetupEERouter", `"fmt"`, `v2pkg`, "doc should also be removed"} {
		if strings.Contains(got, forbidden) {
			t.Fatalf("expected %q removed, got:\n%s", forbidden, got)
		}
	}
	for _, required := range []string{"//go:build ee", `_ "net/http/pprof"`, `"strings"`, "func KeepMe", "// KeepMe doc should stay."} {
		if !strings.Contains(got, required) {
			t.Fatalf("expected %q preserved, got:\n%s", required, got)
		}
	}
}

func TestDeriveFileDropsEmptyImportBlock(t *testing.T) {
	src := `//go:build !ee

package router

import "fmt"

func SetupEERouter() { fmt.Println("noop") }
`
	item, ok, err := deriveFile("internal/router/stub.go", []byte(src), map[string]bool{"SetupEERouter": true})
	if err != nil || !ok {
		t.Fatalf("deriveFile failed: ok=%v err=%v", ok, err)
	}
	if strings.Contains(string(item.content), "import") {
		t.Fatalf("expected empty import decl removed, got:\n%s", string(item.content))
	}
}

func TestDeriveFileSkipsCommunityTestSuitesButKeepsTestHelpers(t *testing.T) {
	suiteSrc := `//go:build !ee

package demo

import "testing"

func TestCommunityOnly(t *testing.T) {}
`
	if _, ok, err := deriveFile("internal/demo/foo_test.go", []byte(suiteSrc), nil); err != nil || ok {
		t.Fatalf("expected community test suite skipped: ok=%v err=%v", ok, err)
	}

	helperSrc := `//go:build !ee

package demo

func newTestHelper() int { return 42 }
`
	item, ok, err := deriveFile("internal/demo/helper_test.go", []byte(helperSrc), nil)
	if err != nil || !ok {
		t.Fatalf("expected test helper derived: ok=%v err=%v", ok, err)
	}
	if item.targetRel != "internal/demo/helper_omh_ee_baseline_test.go" {
		t.Fatalf("unexpected test helper target: %s", item.targetRel)
	}
}

func TestDiscoverTrampolinesValidatesBuildTagAndCollectsMethods(t *testing.T) {
	tmp := t.TempDir()
	goodDir := filepath.Join(tmp, "good", "internal", "router")
	if err := os.MkdirAll(goodDir, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(goodDir, "tramp_ee.go"), []byte(`//go:build ee

package router

type R struct{}

func SetupEERouter() {}
func (r *R) Bind() {}
func init() {}
`), 0o644); err != nil {
		t.Fatal(err)
	}

	syms, errs := discoverTrampolines(filepath.Join(tmp, "good"))
	if len(errs) != 0 {
		t.Fatalf("unexpected errors: %v", errs)
	}
	pkg := syms["internal/router"]
	if !pkg["SetupEERouter"] || !pkg["R.Bind"] || pkg["init"] {
		t.Fatalf("unexpected trampoline symbols: %v", pkg)
	}

	badDir := filepath.Join(tmp, "bad", "internal", "router")
	if err := os.MkdirAll(badDir, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(badDir, "bad.go"), []byte("//go:build !ee\n\npackage router\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	_, errs = discoverTrampolines(filepath.Join(tmp, "bad"))
	if len(errs) != 1 || !strings.Contains(errs[0], "trampoline missing affirmative //go:build ee tag") {
		t.Fatalf("expected missing ee tag error, got: %v", errs)
	}
}
