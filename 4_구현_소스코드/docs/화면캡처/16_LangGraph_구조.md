# LangGraph 구조 (요구사항정의서 4.3)

`python scripts/ask.py --graph` 출력이다. `retrieve → generate` 두 노드로 이루어진다. 코드는 `rag/graph.py`의 `graph()`다.

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	retrieve(retrieve)
	generate(generate)
	__end__([<p>__end__</p>]):::last
	__start__ --> retrieve;
	retrieve --> generate;
	generate --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc

```
