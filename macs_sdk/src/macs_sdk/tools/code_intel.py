"""代码理解工具 — 基于 tree-sitter 的 AST 解析和结构化查询。

提供三个 Agent 工具：
1. get_symbols — 查看文件的函数/类/方法签名
2. find_references — 搜索符号在项目中的定义和引用
3. get_dependencies — 查看文件的 import 依赖关系

以及启动时的项目骨架生成。
"""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel

try:
    import tree_sitter_python as tspython
    from tree_sitter import Language, Parser

    PY_LANGUAGE = Language(tspython.language())
    TREE_SITTER_AVAILABLE = True
except Exception:
    TREE_SITTER_AVAILABLE = False


class SymbolInfo(BaseModel):
    """单个符号（函数/类/方法）的信息。"""

    name: str
    kind: str  # "function" | "class" | "method"
    line_start: int
    line_end: int
    signature: str
    parent: str | None = None


class FileSymbols(BaseModel):
    path: str
    symbols: list[SymbolInfo]
    error: str | None = None


class Reference(BaseModel):
    path: str
    line: int
    context: str


class SymbolReferences(BaseModel):
    symbol: str
    definition: Reference | None = None
    references: list[Reference] = []


class ImportItem(BaseModel):
    source: str
    names: list[str]


class FileDependency(BaseModel):
    path: str
    imports_from: list[ImportItem] = []
    imported_by: list[ImportItem] = []


class ProjectSkeleton(BaseModel):
    total_files: int
    python_files: int
    skeleton_text: str


class CodeIndex:
    """Workspace 的代码索引管理器。"""

    def __init__(self, workspace: str) -> None:
        self.workspace = Path(workspace).resolve()
        self._parser: Parser | None = None
        self._cache: dict[str, tuple[float, FileSymbols]] = {}

        if TREE_SITTER_AVAILABLE:
            self._parser = Parser(PY_LANGUAGE)

    @property
    def available(self) -> bool:
        return self._parser is not None

    def _python_files(self) -> list[Path]:
        """列出 workspace 中所有 .py 文件（排除隐藏目录和 __pycache__）。"""
        results = []
        for p in self.workspace.rglob("*.py"):
            parts = p.relative_to(self.workspace).parts
            if any(part.startswith(".") or part == "__pycache__" for part in parts):
                continue
            if p.name.endswith(".bak"):
                continue
            results.append(p)
        return sorted(results)

    def _parse_file_symbols(self, filepath: Path) -> FileSymbols:
        """解析单个文件的符号信息。"""
        rel_path = str(filepath.relative_to(self.workspace))

        mtime = filepath.stat().st_mtime
        if rel_path in self._cache:
            cached_mtime, cached_result = self._cache[rel_path]
            if cached_mtime == mtime:
                return cached_result

        if not self._parser:
            return FileSymbols(path=rel_path, symbols=[], error="tree-sitter 不可用")

        try:
            source = filepath.read_bytes()
            tree = self._parser.parse(source)
        except Exception as e:
            result = FileSymbols(path=rel_path, symbols=[], error=str(e))
            self._cache[rel_path] = (mtime, result)
            return result

        symbols: list[SymbolInfo] = []
        lines = source.decode("utf-8", errors="replace").splitlines()

        for child in tree.root_node.children:
            if child.type == "function_definition":
                sym = self._extract_function(child, lines, parent=None)
                if sym:
                    symbols.append(sym)

            elif child.type == "decorated_definition":
                inner = None
                for sub in child.children:
                    if sub.type in ("function_definition", "class_definition"):
                        inner = sub
                        break
                if inner and inner.type == "function_definition":
                    sym = self._extract_function(inner, lines, parent=None)
                    if sym:
                        sym.line_start = child.start_point[0] + 1
                        symbols.append(sym)
                elif inner and inner.type == "class_definition":
                    cls_symbols = self._extract_class(inner, lines)
                    if cls_symbols:
                        cls_symbols[0].line_start = child.start_point[0] + 1
                        symbols.extend(cls_symbols)

            elif child.type == "class_definition":
                symbols.extend(self._extract_class(child, lines))

        result = FileSymbols(path=rel_path, symbols=symbols)
        self._cache[rel_path] = (mtime, result)
        return result

    def _extract_function(
        self, node: object, lines: list[str], parent: str | None,
    ) -> SymbolInfo | None:
        name_node = node.child_by_field_name("name")  # type: ignore[union-attr]
        if not name_node:
            return None
        name = name_node.text.decode("utf-8")  # type: ignore[union-attr]
        line_start = node.start_point[0] + 1  # type: ignore[union-attr]
        line_end = node.end_point[0] + 1  # type: ignore[union-attr]

        sig_line = lines[line_start - 1].strip() if line_start - 1 < len(lines) else name
        sig_line = re.sub(r":\s*$", "", sig_line)
        if sig_line.startswith("def "):
            sig_line = sig_line[4:]
        if sig_line.startswith("async def "):
            sig_line = sig_line[10:]

        return SymbolInfo(
            name=name,
            kind="method" if parent else "function",
            line_start=line_start,
            line_end=line_end,
            signature=sig_line,
            parent=parent,
        )

    def _extract_class(self, node: object, lines: list[str]) -> list[SymbolInfo]:
        name_node = node.child_by_field_name("name")  # type: ignore[union-attr]
        if not name_node:
            return []
        class_name = name_node.text.decode("utf-8")  # type: ignore[union-attr]
        line_start = node.start_point[0] + 1  # type: ignore[union-attr]
        line_end = node.end_point[0] + 1  # type: ignore[union-attr]

        sig_line = lines[line_start - 1].strip() if line_start - 1 < len(lines) else class_name
        sig_line = re.sub(r":\s*$", "", sig_line)
        if sig_line.startswith("class "):
            sig_line = sig_line[6:]

        result = [
            SymbolInfo(
                name=class_name,
                kind="class",
                line_start=line_start,
                line_end=line_end,
                signature=sig_line,
            ),
        ]

        body = node.child_by_field_name("body")  # type: ignore[union-attr]
        if body:
            for child in body.children:  # type: ignore[union-attr]
                if child.type == "function_definition":
                    sym = self._extract_function(child, lines, parent=class_name)
                    if sym:
                        result.append(sym)
                elif child.type == "decorated_definition":
                    for sub in child.children:
                        if sub.type == "function_definition":
                            sym = self._extract_function(sub, lines, parent=class_name)
                            if sym:
                                sym.line_start = child.start_point[0] + 1
                                result.append(sym)
                            break

        return result

    def get_file_symbols(self, path: str) -> FileSymbols:
        """获取指定文件的符号信息。"""
        filepath = (self.workspace / path).resolve()
        if not str(filepath).startswith(str(self.workspace)):
            return FileSymbols(path=path, symbols=[], error="路径越界")
        if not filepath.exists():
            return FileSymbols(path=path, symbols=[], error="文件不存在")
        if not filepath.suffix == ".py":
            return FileSymbols(path=path, symbols=[], error="不是 Python 文件")
        return self._parse_file_symbols(filepath)

    def find_symbol_references(self, symbol: str) -> SymbolReferences:
        """在整个项目中搜索符号的定义和引用。"""
        result = SymbolReferences(symbol=symbol)
        pattern = re.compile(r"\b" + re.escape(symbol) + r"\b")

        for filepath in self._python_files():
            rel_path = str(filepath.relative_to(self.workspace))

            try:
                source_lines = filepath.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue

            file_symbols = self._parse_file_symbols(filepath)
            defined_lines: set[int] = set()

            for sym in file_symbols.symbols:
                if sym.name == symbol:
                    defined_lines.add(sym.line_start)
                    if sym.line_start <= len(source_lines):
                        ctx = source_lines[sym.line_start - 1][:120]
                    else:
                        ctx = sym.signature
                    ref = Reference(path=rel_path, line=sym.line_start, context=ctx)
                    if sym.kind in ("function", "class") and result.definition is None:
                        result.definition = ref
                    else:
                        result.references.append(ref)

            for i, line in enumerate(source_lines, 1):
                if i in defined_lines:
                    continue
                if pattern.search(line):
                    result.references.append(
                        Reference(path=rel_path, line=i, context=line.strip()[:120]),
                    )

        seen: set[tuple[str, int]] = set()
        deduped: list[Reference] = []
        for ref in result.references:
            key = (ref.path, ref.line)
            if key not in seen:
                seen.add(key)
                deduped.append(ref)
        result.references = deduped

        return result

    def get_file_dependencies(self, path: str) -> FileDependency:
        """获取指定文件的 import 依赖关系。"""
        filepath = (self.workspace / path).resolve()
        if not str(filepath).startswith(str(self.workspace)):
            return FileDependency(path=path)

        rel_path = str(filepath.relative_to(self.workspace))
        result = FileDependency(path=rel_path)

        if not filepath.exists() or not filepath.suffix == ".py":
            return result

        try:
            source = filepath.read_text(encoding="utf-8")
        except OSError:
            return result

        result.imports_from = self._extract_imports(source, rel_path)

        all_py = self._python_files()
        target_module = Path(rel_path).stem

        for other_file in all_py:
            other_rel = str(other_file.relative_to(self.workspace))
            if other_rel == rel_path:
                continue
            try:
                other_source = other_file.read_text(encoding="utf-8")
            except OSError:
                continue

            other_imports = self._extract_imports(other_source, other_rel)
            for imp in other_imports:
                src_stem = Path(imp.source).stem if "/" in imp.source or imp.source.endswith(
                    ".py",
                ) else imp.source
                if src_stem == target_module or imp.source == rel_path:
                    result.imported_by.append(
                        ImportItem(source=other_rel, names=imp.names),
                    )

        return result

    def _extract_imports(self, source: str, rel_path: str) -> list[ImportItem]:
        """从源码文本中提取 import 语句（支持多行 import）。"""
        imports: list[ImportItem] = []
        merged = self._merge_multiline_imports(source)

        for line in merged:
            stripped = line.strip()
            if stripped.startswith("#"):
                continue

            match_from = re.match(
                r"from\s+([\w.]+)\s+import\s+(.+)", stripped,
            )
            if match_from:
                module = match_from.group(1)
                names_str = match_from.group(2)
                names_str = names_str.strip("() ")
                names = [
                    n.strip().split(" as ")[0].strip()
                    for n in names_str.split(",")
                ]
                names = [n for n in names if n and n != "(" and n != ")"]
                resolved = self._resolve_module(module, rel_path)
                imports.append(ImportItem(source=resolved, names=names))
                continue

            match_import = re.match(r"import\s+([\w.]+)", stripped)
            if match_import:
                module = match_import.group(1)
                resolved = self._resolve_module(module, rel_path)
                imports.append(ImportItem(source=resolved, names=[module.split(".")[-1]]))

        return imports

    @staticmethod
    def _merge_multiline_imports(source: str) -> list[str]:
        """将多行 import（括号延续）合并为单行。"""
        result: list[str] = []
        buffer = ""
        in_paren = False
        for line in source.splitlines():
            stripped = line.strip()
            if in_paren:
                buffer += " " + stripped
                if ")" in stripped:
                    in_paren = False
                    result.append(buffer)
                    buffer = ""
            elif stripped.startswith(("from ", "import ")):
                if "(" in stripped and ")" not in stripped:
                    in_paren = True
                    buffer = stripped
                else:
                    result.append(stripped)
            else:
                result.append(stripped)
        if buffer:
            result.append(buffer)
        return result

    def _resolve_module(self, module: str, from_file: str) -> str:
        """尝试将模块名解析为项目内文件路径，失败则返回原始模块名。"""
        if module.startswith("."):
            base_dir = str(Path(from_file).parent)
            module = module.lstrip(".")
            candidate = Path(base_dir) / (module.replace(".", "/") + ".py")
        else:
            candidate = Path(module.replace(".", "/") + ".py")

        full = self.workspace / candidate
        if full.exists():
            return str(candidate)

        parts = module.split(".")
        for i in range(len(parts), 0, -1):
            candidate = Path("/".join(parts[:i]) + ".py")
            if (self.workspace / candidate).exists():
                return str(candidate)

        return module

    _NOTABLE_SUFFIXES = {".md", ".json", ".yaml", ".yml", ".toml", ".txt", ".cfg", ".ini", ".csv"}

    def generate_skeleton(self) -> ProjectSkeleton:
        """生成项目骨架摘要（Python 文件含符号信息，其他文件仅列出名称）。"""
        all_files = list(self.workspace.rglob("*"))
        all_files = [
            f for f in all_files
            if f.is_file()
            and not any(
                part.startswith(".") or part == "__pycache__" or part == "node_modules"
                for part in f.relative_to(self.workspace).parts
            )
            and not f.name.endswith(".bak")
        ]
        py_files = [f for f in all_files if f.suffix == ".py"]
        other_notable = [f for f in all_files if f.suffix in self._NOTABLE_SUFFIXES]

        lines: list[str] = []
        lines.append(f"文件数：{len(all_files)}，Python: {len(py_files)}")
        lines.append("")

        dir_entries: dict[str, list[str]] = {}

        for pf in py_files:
            rel = pf.relative_to(self.workspace)
            parent = str(rel.parent) if str(rel.parent) != "." else "."
            if parent not in dir_entries:
                dir_entries[parent] = []

            file_symbols = self._parse_file_symbols(pf)
            funcs = [s for s in file_symbols.symbols if s.kind == "function"]
            classes = [s for s in file_symbols.symbols if s.kind == "class"]
            methods = [s for s in file_symbols.symbols if s.kind == "method"]
            loc = len(pf.read_text(encoding="utf-8", errors="replace").splitlines())

            parts = []
            if classes:
                parts.append(f"{len(classes)}c")
            if funcs:
                parts.append(f"{len(funcs)}f")
            if methods:
                parts.append(f"{len(methods)}m")
            summary = "/".join(parts) if parts else "empty"

            dir_entries[parent].append(f"  {rel.name} ({loc}L, {summary})")

        for of in other_notable:
            rel = of.relative_to(self.workspace)
            parent = str(rel.parent) if str(rel.parent) != "." else "."
            if parent not in dir_entries:
                dir_entries[parent] = []
            dir_entries[parent].append(f"  {rel.name}")

        for dirname in sorted(dir_entries.keys()):
            if dirname == ".":
                lines.append("./")
            else:
                lines.append(f"{dirname}/")
            for entry in sorted(dir_entries[dirname]):
                lines.append(entry)

        skeleton_text = "\n".join(lines)

        return ProjectSkeleton(
            total_files=len(all_files),
            python_files=len(py_files),
            skeleton_text=skeleton_text,
        )


def format_symbols(file_symbols: FileSymbols) -> str:
    """将 FileSymbols 格式化为 Agent 友好的文本。"""
    if file_symbols.error:
        return f"错误：{file_symbols.error}"
    if not file_symbols.symbols:
        return f"{file_symbols.path}：无符号定义"

    lines: list[str] = []
    current_class: str | None = None

    for sym in file_symbols.symbols:
        if sym.kind == "class":
            current_class = sym.name
            lines.append(
                f"class {sym.signature} (line {sym.line_start}-{sym.line_end}):",
            )
        elif sym.kind == "method" and sym.parent == current_class:
            lines.append(f"  def {sym.signature}  (line {sym.line_start})")
        else:
            current_class = None
            lines.append(
                f"def {sym.signature}  (line {sym.line_start}-{sym.line_end})",
            )

    return "\n".join(lines)


def format_references(refs: SymbolReferences) -> str:
    """将 SymbolReferences 格式化为 Agent 友好的文本。"""
    lines: list[str] = [f"符号：{refs.symbol}"]
    if refs.definition:
        lines.append(f"定义：{refs.definition.path}:{refs.definition.line}")
    else:
        lines.append("定义：未找到")

    if refs.references:
        lines.append(f"引用（{len(refs.references)} 处）：")
        for ref in refs.references[:30]:
            lines.append(f"  {ref.path}:{ref.line} — {ref.context}")
        if len(refs.references) > 30:
            lines.append(f"  ...还有 {len(refs.references) - 30} 处引用")
    else:
        lines.append("引用：无")

    return "\n".join(lines)


def format_dependencies(dep: FileDependency) -> str:
    """将 FileDependency 格式化为 Agent 友好的文本。"""
    lines: list[str] = [f"文件：{dep.path}"]

    if dep.imports_from:
        lines.append("导入：")
        for imp in dep.imports_from:
            names = ", ".join(imp.names[:5])
            if len(imp.names) > 5:
                names += f" ...共 {len(imp.names)} 个"
            lines.append(f"  {imp.source} — {names}")
    else:
        lines.append("导入：无")

    if dep.imported_by:
        lines.append("被导入：")
        for imp in dep.imported_by:
            names = ", ".join(imp.names[:5])
            lines.append(f"  {imp.source} — {names}")
    else:
        lines.append("被导入：无")

    return "\n".join(lines)


async def get_symbols_tool(path: str, workspace: str, index: CodeIndex | None = None) -> str:
    """Agent 工具：查看文件的函数/类/方法签名。"""
    idx = index or CodeIndex(workspace)
    file_symbols = idx.get_file_symbols(path)
    return format_symbols(file_symbols)


async def find_references_tool(symbol: str, workspace: str, index: CodeIndex | None = None) -> str:
    """Agent 工具：搜索符号在项目中的定义和引用。"""
    idx = index or CodeIndex(workspace)
    refs = idx.find_symbol_references(symbol)
    return format_references(refs)


async def get_dependencies_tool(path: str, workspace: str, index: CodeIndex | None = None) -> str:
    """Agent 工具：查看文件的 import 依赖关系。"""
    idx = index or CodeIndex(workspace)
    dep = idx.get_file_dependencies(path)
    return format_dependencies(dep)
