#!/usr/bin/env python3
"""Demo script for chat mode."""

import asyncio
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))


async def main():
    """Run a chat session with Pano."""
    from pano.agent import chat_loop
    from pano.config import load_config

    # Load config
    config = await load_config()

    # Run chat loop (default workspace is current directory)
    workspace = str(Path.cwd())
    
    try:
        history = await chat_loop(
            config=config,
            workspace=workspace,
        )
        print(f"\n✅ 对话完成，共 {len(history)} 条消息")
    except KeyboardInterrupt:
        print("\n👋 会话已中断")
    except Exception as e:
        print(f"\n❌ 错误：{e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
