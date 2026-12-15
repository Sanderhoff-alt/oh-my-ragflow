package main

import (
	"bytes"
	"flag"
	"fmt"
	"go/ast"
	"go/build/constraint"
	"go/format"
	"go/parser"
	"go/token"
	"io/fs"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

var excludedDirs = map[string]bool{".git": true, "vendor": true, "node_modules": true, "extensions": true, "web": true}

type derivedFile struct {
	targetRel, pkgDir string
	content           []byte
	stripped          int
}

func main() {
	buildDir := flag.String("build-dir", "", "Build workspace where *_omh_ee_baseline*.go files are written in-place.")
	checkOnly := flag.Bool("check-only", false, "Dry-run derivation in memory without writing any files.")
	upstreamDir := flag.String("upstream", "", "Read-only upstream source directory (used with --check-only).")
	trampolinesDir := flag.String("trampolines-dir", "", "Directory of trampoline .go files whose symbols are stripped.")
	flag.Parse()

	srcDir := *buildDir
	if *checkOnly && *upstreamDir != "" {
		srcDir = *upstreamDir
	}
	if srcDir == "" {
		fmt.Fprintln(os.Stderr, "Error: --build-dir (or --upstream with --check-only) is required")
		os.Exit(2)
	}
	if info, err := os.Stat(srcDir); err != nil || !info.IsDir() {
		fmt.Fprintf(os.Stderr, "Error: source directory not found: %s\n", srcDir)
		os.Exit(1)
	}
	derived, errs := deriveAll(srcDir, *trampolinesDir)
	if len(errs) > 0 {
		for _, err := range errs {
			fmt.Fprintf(os.Stderr, "[FAIL] %s\n", err)
		}
		os.Exit(1)
	}
	pkgs, stripped := map[string]bool{}, 0
	for _, d := range derived {
		if !*checkOnly {
			if err := os.WriteFile(filepath.Join(srcDir, filepath.FromSlash(d.targetRel)), d.content, 0o644); err != nil {
				fmt.Fprintf(os.Stderr, "[FAIL] write %s: %v\n", d.targetRel, err)
				os.Exit(1)
			}
		}
		pkgs[d.pkgDir], stripped = true, stripped+d.stripped
	}
	fmt.Printf("[PASS] Derived %d EE baseline file(s) across %d package(s) (stripped %d trampoline-overridden symbol(s)).\n",
		len(derived), len(pkgs), stripped)
}

func deriveAll(srcDir, trampolinesDir string) ([]derivedFile, []string) {
	trampolines, errs := discoverTrampolines(trampolinesDir)
	var derived []derivedFile
	err := filepath.WalkDir(srcDir, func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if d.IsDir() {
			if path != srcDir && excludedDirs[d.Name()] {
				return filepath.SkipDir
			}
			return nil
		}
		name := d.Name()
		if !strings.HasSuffix(name, ".go") || strings.HasSuffix(name, "_omh_ee_baseline.go") || strings.HasSuffix(name, "_omh_ee_baseline_test.go") {
			return nil
		}
		src, err := os.ReadFile(path)
		if err != nil {
			errs = append(errs, fmt.Sprintf("read %s: %v", path, err))
			return nil
		}
		rel, _ := filepath.Rel(srcDir, path)
		if item, ok, err := deriveFile(filepath.ToSlash(rel), src, trampolines[filepath.ToSlash(filepath.Dir(rel))]); err != nil {
			errs = append(errs, err.Error())
		} else if ok {
			derived = append(derived, item)
		}
		return nil
	})
	if err != nil {
		errs = append(errs, err.Error())
	}
	return derived, errs
}

func discoverTrampolines(dir string) (map[string]map[string]bool, []string) {
	syms := map[string]map[string]bool{}
	if dir == "" {
		return syms, nil
	}
	if info, err := os.Stat(dir); err != nil || !info.IsDir() {
		return syms, []string{fmt.Sprintf("trampolines directory not found: %s", dir)}
	}
	var errs []string
	_ = filepath.WalkDir(dir, func(path string, d fs.DirEntry, err error) error {
		if err != nil || d.IsDir() || !strings.HasSuffix(d.Name(), ".go") {
			return err
		}
		rel, _ := filepath.Rel(dir, path)
		f, err := parser.ParseFile(token.NewFileSet(), path, nil, parser.ParseComments)
		if err != nil {
			errs = append(errs, fmt.Sprintf("trampoline parse error in %s: %v", filepath.ToSlash(rel), err))
			return nil
		}
		if expr, err := extractBuildExpr(f); err != nil || expr == nil || expr.Eval(func(t string) bool { return t != "ee" }) {
			errs = append(errs, fmt.Sprintf("trampoline missing affirmative //go:build ee tag: %s", filepath.ToSlash(rel)))
		}
		pkg := filepath.ToSlash(filepath.Dir(rel))
		for _, decl := range f.Decls {
			if fn, ok := decl.(*ast.FuncDecl); ok {
				if key := funcKey(fn); key != "" {
					if syms[pkg] == nil {
						syms[pkg] = map[string]bool{}
					}
					syms[pkg][key] = true
				}
			}
		}
		return nil
	})
	return syms, errs
}

func deriveFile(relSlash string, src []byte, trampolineSyms map[string]bool) (derivedFile, bool, error) {
	fset := token.NewFileSet()
	f, err := parser.ParseFile(fset, relSlash, src, parser.ParseComments)
	if err != nil {
		return derivedFile{}, false, nil
	}
	expr, err := extractBuildExpr(f)
	if err != nil || expr == nil {
		return derivedFile{}, false, nil
	}
	flipped, changed := flipNotEE(expr)
	if !changed || (strings.HasSuffix(relSlash, "_test.go") && hasTestFunc(f)) {
		return derivedFile{}, false, nil
	}
	rewriteBuildComments(f, "//go:build "+flipped.String())
	cmap := ast.NewCommentMap(fset, f, f.Comments)
	stripped := 0
	if len(trampolineSyms) > 0 {
		kept := f.Decls[:0]
		for _, d := range f.Decls {
			if fn, ok := d.(*ast.FuncDecl); ok && trampolineSyms[funcKey(fn)] {
				stripped++
				continue
			}
			kept = append(kept, d)
		}
		f.Decls = kept
		if stripped > 0 {
			pruneUnusedImports(f)
		}
	}
	f.Comments = cmap.Filter(f).Comments()
	var buf bytes.Buffer
	if err := format.Node(&buf, fset, f); err != nil {
		return derivedFile{}, false, fmt.Errorf("format %s: %w", relSlash, err)
	}
	target := strings.TrimSuffix(relSlash, ".go") + "_omh_ee_baseline.go"
	if strings.HasSuffix(relSlash, "_test.go") {
		target = strings.TrimSuffix(relSlash, "_test.go") + "_omh_ee_baseline_test.go"
	}
	return derivedFile{target, filepath.ToSlash(filepath.Dir(relSlash)), buf.Bytes(), stripped}, true, nil
}

func extractBuildExpr(f *ast.File) (constraint.Expr, error) {
	var plus constraint.Expr
	for _, cg := range f.Comments {
		for _, c := range cg.List {
			if cg.End() >= f.Package {
				break
			}
			if constraint.IsGoBuild(c.Text) {
				return constraint.Parse(c.Text)
			}
			if constraint.IsPlusBuild(c.Text) {
				e, err := constraint.Parse(c.Text)
				if err != nil {
					return nil, err
				}
				if plus == nil {
					plus = e
				} else {
					plus = &constraint.AndExpr{X: plus, Y: e}
				}
			}
		}
	}
	return plus, nil
}

func flipNotEE(e constraint.Expr) (constraint.Expr, bool) {
	switch n := e.(type) {
	case *constraint.NotExpr:
		if t, ok := n.X.(*constraint.TagExpr); ok && t.Tag == "ee" {
			return &constraint.TagExpr{Tag: "ee"}, true
		}
		x, c := flipNotEE(n.X)
		return &constraint.NotExpr{X: x}, c
	case *constraint.AndExpr:
		x, cx := flipNotEE(n.X)
		y, cy := flipNotEE(n.Y)
		return &constraint.AndExpr{X: x, Y: y}, cx || cy
	case *constraint.OrExpr:
		x, cx := flipNotEE(n.X)
		y, cy := flipNotEE(n.Y)
		return &constraint.OrExpr{X: x, Y: y}, cx || cy
	}
	return e, false
}

func rewriteBuildComments(f *ast.File, goBuildLine string) {
	replaced, groups := false, f.Comments[:0]
	for _, cg := range f.Comments {
		if cg.End() >= f.Package {
			groups = append(groups, cg)
			continue
		}
		kept := cg.List[:0]
		for _, c := range cg.List {
			if constraint.IsGoBuild(c.Text) || constraint.IsPlusBuild(c.Text) {
				if !replaced {
					c.Text, replaced = goBuildLine, true
					kept = append(kept, c)
				}
				continue
			}
			kept = append(kept, c)
		}
		if len(kept) > 0 {
			cg.List = kept
			groups = append(groups, cg)
		}
	}
	f.Comments = groups
}

func hasTestFunc(f *ast.File) bool {
	for _, d := range f.Decls {
		if fn, ok := d.(*ast.FuncDecl); ok && fn.Recv == nil {
			for _, p := range []string{"Test", "Benchmark", "Example", "Fuzz"} {
				if strings.HasPrefix(fn.Name.Name, p) {
					return true
				}
			}
		}
	}
	return false
}

func funcKey(fn *ast.FuncDecl) string {
	if fn.Name == nil || fn.Name.Name == "init" || fn.Name.Name == "_" {
		return ""
	}
	if fn.Recv == nil || len(fn.Recv.List) == 0 {
		return fn.Name.Name
	}
	for t := fn.Recv.List[0].Type; ; {
		switch x := t.(type) {
		case *ast.StarExpr:
			t = x.X
		case *ast.IndexExpr:
			t = x.X
		case *ast.IndexListExpr:
			t = x.X
		case *ast.Ident:
			return x.Name + "." + fn.Name.Name
		default:
			return ""
		}
	}
}

func pruneUnusedImports(f *ast.File) {
	used := map[string]bool{}
	for _, d := range f.Decls {
		if gd, ok := d.(*ast.GenDecl); ok && gd.Tok == token.IMPORT {
			continue
		}
		ast.Inspect(d, func(n ast.Node) bool {
			if id, ok := n.(*ast.Ident); ok {
				used[id.Name] = true
			}
			return true
		})
	}
	decls := f.Decls[:0]
	for _, d := range f.Decls {
		gd, ok := d.(*ast.GenDecl)
		if !ok || gd.Tok != token.IMPORT {
			decls = append(decls, d)
			continue
		}
		specs := gd.Specs[:0]
		for _, s := range gd.Specs {
			if importUsed(s.(*ast.ImportSpec), used) {
				specs = append(specs, s)
			}
		}
		if len(specs) > 0 {
			gd.Specs = specs
			decls = append(decls, gd)
		}
	}
	f.Decls = decls
}

func importUsed(spec *ast.ImportSpec, used map[string]bool) bool {
	if spec.Name != nil {
		return spec.Name.Name == "_" || spec.Name.Name == "." || used[spec.Name.Name]
	}
	p, err := strconv.Unquote(spec.Path.Value)
	if err != nil {
		return true
	}
	segs := strings.Split(strings.Trim(p, "/"), "/")
	seg := segs[len(segs)-1]
	if len(segs) >= 2 && len(seg) >= 2 && seg[0] == 'v' {
		if _, err := strconv.Atoi(seg[1:]); err == nil {
			seg = segs[len(segs)-2]
		}
	}
	if i := strings.IndexByte(seg, '.'); i != -1 {
		seg = seg[:i]
	}
	for _, part := range strings.Split(seg, "-") {
		if part != "" && used[part] {
			return true
		}
	}
	return false
}
