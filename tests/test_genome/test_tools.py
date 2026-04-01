"""Tests for tool implementations."""

from __future__ import annotations

import pytest

from pano.genome.tool_impl.base import ToolResult, validate_path_in_workspace
from pano.genome.tool_impl.bash import bash_tool
from pano.genome.tool_impl.edit_file import edit_file_tool
from pano.genome.tool_impl.list_dir import list_dir_tool
from pano.genome.tool_impl.read_file import read_file_tool
from pano.genome.tool_impl.write_file import write_file_tool
from pano.genome.tools import (
    EVOLUTION_TOOL_SCHEMAS,
    TOOL_SCHEMAS,
    _truncate_output,
    dispatch_tool,
)


class TestBase:
    def test_tool_result(self):
        r = ToolResult(success=True, output="ok")
        assert r.success
        assert r.output == "ok"
        assert r.error is None

    def test_validate_path_ok(self, tmp_workspace):
        p = validate_path_in_workspace("foo.py", str(tmp_workspace))
        assert str(p).startswith(str(tmp_workspace))

    def test_validate_path_escape(self, tmp_workspace):
        with pytest.raises(ValueError, match="越界"):
            validate_path_in_workspace("../../etc/passwd", str(tmp_workspace))


class TestBash:
    async def test_allowed_command(self, tmp_workspace):
        r = await bash_tool(
            "echo hello",
            allowed_commands=["echo"],
            workspace=str(tmp_workspace),
            timeout=5,
        )
        assert r.success
        assert "hello" in r.output

    async def test_blocked_command(self, tmp_workspace):
        r = await bash_tool(
            "curl http://x",
            allowed_commands=["echo"],
            workspace=str(tmp_workspace),
            timeout=5,
        )
        assert not r.success
        assert "白名单" in r.error

    async def test_timeout(self, tmp_workspace):
        r = await bash_tool(
            "sleep 10",
            allowed_commands=["sleep"],
            workspace=str(tmp_workspace),
            timeout=1,
        )
        assert not r.success
        assert "超时" in r.error

    async def test_malformed_command_no_crash(self, tmp_workspace):
        """shlex.split used to raise ValueError on unclosed quotes; verify graceful handling."""
        r = await bash_tool(
            "echo 'unclosed quote",
            allowed_commands=["echo"],
            workspace=str(tmp_workspace),
            timeout=5,
        )
        assert isinstance(r, ToolResult)

    async def test_empty_command(self, tmp_workspace):
        r = await bash_tool(
            "",
            allowed_commands=["echo"],
            workspace=str(tmp_workspace),
            timeout=5,
        )
        assert not r.success
        assert "空命令" in r.error


class TestReadFile:
    async def test_read_existing(self, tmp_workspace):
        f = tmp_workspace / "test.py"
        f.write_text("line1\nline2\nline3\n")
        r = await read_file_tool("test.py", workspace=str(tmp_workspace))
        assert r.success
        assert "line1" in r.output
        assert r.metadata["total_lines"] == 3

    async def test_read_nonexistent(self, tmp_workspace):
        r = await read_file_tool("nope.py", workspace=str(tmp_workspace))
        assert not r.success
        assert "不存在" in r.error

    async def test_read_with_offset_limit(self, tmp_workspace):
        f = tmp_workspace / "big.txt"
        f.write_text("\n".join(f"line{i}" for i in range(100)))
        r = await read_file_tool(
            "big.txt", workspace=str(tmp_workspace), offset=10, limit=5,
        )
        assert r.success
        assert r.metadata["shown_from"] == 10
        assert r.metadata["shown_to"] == 14


class TestWriteFile:
    async def test_create_new(self, tmp_workspace):
        r = await write_file_tool(
            "new.py", "print('hi')\n", workspace=str(tmp_workspace),
        )
        assert r.success
        assert (tmp_workspace / "new.py").exists()
        assert r.metadata["write_mode"] == "create"

    async def test_overwrite_with_backup(self, tmp_workspace):
        f = tmp_workspace / "old.py"
        f.write_text("old content")
        r = await write_file_tool(
            "old.py", "new content", workspace=str(tmp_workspace),
        )
        assert r.success
        assert r.metadata["write_mode"] == "overwrite"
        assert (tmp_workspace / "old.py.bak").exists()

    async def test_create_nested_dirs(self, tmp_workspace):
        r = await write_file_tool(
            "a/b/c.py", "x", workspace=str(tmp_workspace),
        )
        assert r.success
        assert (tmp_workspace / "a" / "b" / "c.py").exists()


class TestEditFile:
    async def test_exact_match(self, tmp_workspace):
        f = tmp_workspace / "code.py"
        f.write_text("def foo():\n    return 1\n")
        r = await edit_file_tool(
            "code.py", "return 1", "return 2",
            workspace=str(tmp_workspace),
        )
        assert r.success
        assert "return 2" in f.read_text()

    async def test_indent_tolerant(self, tmp_workspace):
        f = tmp_workspace / "code.py"
        f.write_text("    def foo():\n        return 1\n")
        r = await edit_file_tool(
            "code.py",
            "def foo():\n    return 1",
            "def foo():\n    return 2",
            workspace=str(tmp_workspace),
        )
        assert r.success
        assert "容差" in r.output

    async def test_no_match_with_hint(self, tmp_workspace):
        f = tmp_workspace / "code.py"
        f.write_text("def foo():\n    return 1\n")
        r = await edit_file_tool(
            "code.py", "totally wrong", "replacement",
            workspace=str(tmp_workspace),
        )
        assert not r.success
        assert "未找到" in r.error

    async def test_append_mode(self, tmp_workspace):
        f = tmp_workspace / "code.py"
        f.write_text("line1\n")
        r = await edit_file_tool(
            "code.py", "", "line2", workspace=str(tmp_workspace),
        )
        assert r.success
        assert "line2" in f.read_text()

    async def test_multiple_matches_rejected(self, tmp_workspace):
        f = tmp_workspace / "code.py"
        f.write_text("x = 1\nx = 1\n")
        r = await edit_file_tool(
            "code.py", "x = 1", "x = 2",
            workspace=str(tmp_workspace),
        )
        assert not r.success
        assert "2 处" in r.error


class TestListDir:
    async def test_list_workspace(self, tmp_workspace):
        (tmp_workspace / "a.py").write_text("a")
        (tmp_workspace / "subdir").mkdir()
        r = await list_dir_tool(".", workspace=str(tmp_workspace))
        assert r.success
        assert "a.py" in r.output
        assert "subdir/" in r.output

    async def test_empty_dir(self, tmp_workspace):
        r = await list_dir_tool(".", workspace=str(tmp_workspace))
        assert r.success
        assert "空目录" in r.output

    async def test_nonexistent_dir(self, tmp_workspace):
        r = await list_dir_tool("nope", workspace=str(tmp_workspace))
        assert not r.success
        assert "不存在" in r.error


class TestToolSchemas:
    """v2.98: Evolution tool set and dispatch restrictions."""

    def test_evolution_schemas_no_bash(self):
        names = {s["function"]["name"] for s in EVOLUTION_TOOL_SCHEMAS}
        assert "bash" not in names
        assert "web_search" not in names

    def test_evolution_schemas_has_file_tools(self):
        names = {s["function"]["name"] for s in EVOLUTION_TOOL_SCHEMAS}
        assert "read_file" in names
        assert "edit_file" in names
        assert "write_file" in names
        assert "list_dir" in names

    def test_full_schemas_has_all(self):
        names = {s["function"]["name"] for s in TOOL_SCHEMAS}
        assert "bash" in names
        assert "web_search" in names
        assert "read_file" in names

    async def test_dispatch_blocks_bash_in_evolution(self, tmp_workspace):
        result = await dispatch_tool(
            "bash",
            {"command": "echo hello"},
            workspace=str(tmp_workspace),
            allowed_commands=["echo"],
            evolution_mode=True,
        )
        assert "ERROR" in result
        assert "进化模式" in result

    async def test_dispatch_allows_read_in_evolution(self, tmp_workspace):
        (tmp_workspace / "test.py").write_text("hello\n")
        result = await dispatch_tool(
            "read_file",
            {"path": "test.py"},
            workspace=str(tmp_workspace),
            allowed_commands=[],
            evolution_mode=True,
        )
        assert "hello" in result

    def test_truncate_output_short(self):
        assert _truncate_output("short") == "short"

    def test_truncate_output_long(self):
        long_text = "x" * 20000
        truncated = _truncate_output(long_text)
        assert len(truncated) < len(long_text)
        assert "截断" in truncated
