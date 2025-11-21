# Architecture Diagrams

## 1. ENTITY RELATIONSHIP DIAGRAM (ERD)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          DATA MODELS (Dataclasses)                          │
└─────────────────────────────────────────────────────────────────────────────┘

    ┌──────────────────────────────────────┐
    │  InternalGraphRepresentation         │
    ├──────────────────────────────────────┤
    │ - edges: List[Tuple[str, str]]       │
    ├──────────────────────────────────────┤
    │ + __len__() -> int                   │
    │ + is_empty() -> bool                 │
    └──────────────────────────────────────┘
              │
              │ used by
              ▼
    ┌──────────────────────────────────────┐
    │  NetworkXGraphAdapter                │
    ├──────────────────────────────────────┤
    │ - _graph: nx.DiGraph                 │
    │ - _metrics: GraphMetrics             │
    │ - _analysis_df: pd.DataFrame         │
    ├──────────────────────────────────────┤
    │ + compute_metrics()                  │
    │ + get_dataframe_analysis()           │
    │ + extract_subgraph_topk_1hop()       │
    │ + get_networkx_graph()               │
    └──────────────────────────────────────┘
              △
              │ implements
              │
    ┌──────────────────────────────────────┐
    │    GraphOperations (ABC)             │
    ├──────────────────────────────────────┤
    │ + compute_metrics() [abstract]       │
    │ + extract_subgraph_topk_1hop()       │
    │ + get_dataframe_analysis()           │
    │ + num_nodes()                        │
    │ + num_edges()                        │
    └──────────────────────────────────────┘


    ┌──────────────────────────────────────┐
    │     GraphMetrics                     │
    ├──────────────────────────────────────┤
    │ - pagerank: Dict[str, float]         │
    │ - hubs: Dict[str, float]             │
    │ - authorities: Dict[str, float]      │
    │ - in_degree: Dict[str, int]          │
    │ - out_degree: Dict[str, int]         │
    └──────────────────────────────────────┘
              △
              │ stored in
              │
    ┌──────────────────────────────────────┐
    │    NodeAnalysis                      │
    ├──────────────────────────────────────┤
    │ - node: str                          │
    │ - pagerank: float                    │
    │ - authority: float                   │
    │ - hub: float                         │
    │ - in_degree: int                     │
    │ - out_degree: int                    │
    └──────────────────────────────────────┘
```

---

## 2. CLASS HIERARCHY DIAGRAM

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         STRATEGY PATTERN: Readers                           │
└─────────────────────────────────────────────────────────────────────────────┘

    ┌────────────────────────────────┐
    │     EdgeReader (ABC)           │
    ├────────────────────────────────┤
    │ + read(file, max_edges)        │
    │ # _parse_line(line)            │
    └────────────────────────────────┘
            △           △
            │           │
      ┌─────┘           └──────┐
      │                        │
      ▼                        ▼
┌──────────────────┐  ┌──────────────────┐
│SimpleEdgeReader  │  │SnowballEdgeReader│
├──────────────────┤  ├──────────────────┤
│Read first N      │  │BFS-based         │
│edges sequentially│  │sampling from     │
│                  │  │first node        │
└──────────────────┘  └──────────────────┘


┌─────────────────────────────────────────────────────────────────────────────┐
│                      STRATEGY PATTERN: Visualizers                          │
└─────────────────────────────────────────────────────────────────────────────┘

    ┌────────────────────────────────┐
    │   GraphVisualizer (ABC)        │
    ├────────────────────────────────┤
    │ + visualize(adapter, path)     │
    └────────────────────────────────┘
            △           △
            │           │
      ┌─────┘           └──────┐
      │                        │
      ▼                        ▼
┌──────────────────┐  ┌──────────────────┐
│PyvisVisualizer   │  │MatplotlibVisualiz│
├──────────────────┤  ├──────────────────┤
│Interactive HTML  │  │Static PNG        │
│(physics-enabled) │  │(spring layout)   │
└──────────────────┘  └──────────────────┘
```

---

## 3. ADAPTER PATTERN DIAGRAM

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        ADAPTER PATTERN: Graph                               │
└─────────────────────────────────────────────────────────────────────────────┘

External Request (Library Agnostic)
         │
         ▼
┌─────────────────────────────────────────────┐
│  GraphOperations (Interface/Protocol)       │
│  - compute_metrics()                        │
│  - extract_subgraph_topk_1hop()             │
│  - get_dataframe_analysis()                 │
│  - num_nodes()                              │
│  - num_edges()                              │
└─────────────────────────────────────────────┘
         △
         │ implements
         │
┌─────────────────────────────────────────────┐
│  NetworkXGraphAdapter                       │
├─────────────────────────────────────────────┤
│  Internal: nx.DiGraph                       │
│  - All NetworkX code encapsulated here      │
│  - Translates to/from GraphOperations       │
└─────────────────────────────────────────────┘
         │
         ▼
    [nx library]
    
ADVANTAGE: If you want to swap networkx → igraph or graph-tool,
only change NetworkXGraphAdapter implementation!
```

---

## 4. COMPLETE PROGRAM FLOW DIAGRAM

```
┌────────────────────────────────────────────────────────────────────────────────┐
│                        EXECUTION FLOW: WebGraphAnalyzer                        │
└────────────────────────────────────────────────────────────────────────────────┘

START (CLI Arguments)
  │
  ├─ --input (file path)
  ├─ --max-edges (limit)
  ├─ --sampling (simple|snowball)
  ├─ --topk (20)
  ├─ --sub_k (50)
  └─ --out-dir (output directory)
      │
      ▼
┌──────────────────────────────────────────────────────────────┐
│  STEP 1: INITIALIZE                                          │
├──────────────────────────────────────────────────────────────┤
│  Choose EdgeReader based on --sampling                       │
│                                                              │
│  if sampling == "snowball":                                  │
│    reader = SnowballEdgeReader()                             │
│  else:                                                       │
│    reader = SimpleEdgeReader()                               │
│                                                              │
│  analyzer = WebGraphAnalyzer(edge_reader=reader)             │
└──────────────────────────────────────────────────────────────┘
      │
      ▼
┌──────────────────────────────────────────────────────────────┐
│  STEP 2: READ EDGES                                          │
├──────────────────────────────────────────────────────────────┤
│  analyzer.analyze(                                           │
│    file_path="web-Stanford.txt",                             │
│    max_edges=1000,                                           │
│    topk=20,                                                  │
│    sub_k=50                                                  │
│  )                                                           │
│                                                              │
│  reader.read(file_path, max_edges)                           │
│    ├─ Parse file line-by-line                               │
│    ├─ Skip comments (#) and empty lines                      │
│    ├─ Extract source, destination tuples                     │
│    └─ Return InternalGraphRepresentation(edges=[...])        │
└──────────────────────────────────────────────────────────────┘
      │
      │ InternalGraphRepresentation
      │ (edges: [(src, dst), ...])
      ▼
┌──────────────────────────────────────────────────────────────┐
│  STEP 3: BUILD GRAPH ADAPTER                                 │
├──────────────────────────────────────────────────────────────┤
│  graph_repr = InternalGraphRepresentation(edges=[...])        │
│  adapter = NetworkXGraphAdapter(graph_repr)                   │
│                                                              │
│  Inside NetworkXGraphAdapter.__init__:                       │
│    ├─ self._graph = nx.DiGraph()                             │
│    ├─ self._graph.add_edges_from(graph_repr.edges)           │
│    ├─ self._metrics = None (lazy compute)                    │
│    └─ self._analysis_df = None (lazy compute)                │
└──────────────────────────────────────────────────────────────┘
      │
      ▼
┌──────────────────────────────────────────────────────────────┐
│  STEP 4: COMPUTE METRICS                                     │
├──────────────────────────────────────────────────────────────┤
│  ranking_df = adapter.get_dataframe_analysis()               │
│                                                              │
│  Inside compute_metrics():                                   │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │ 1. PageRank (nx.pagerank)                            │   │
│  │    - Iterative voting algorithm                      │   │
│  │    - tol=1e-6 (convergence threshold)                │   │
│  │    - max_iter=200                                    │   │
│  │    - Output: Dict[node -> score]                     │   │
│  └──────────────────────────────────────────────────────┘   │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │ 2. HITS (nx.hits)                                    │   │
│  │    - Hubs & Authorities algorithm                    │   │
│  │    - max_iter=200, tol=1e-8                          │   │
│  │    - Output: (hubs dict, authorities dict)           │   │
│  └──────────────────────────────────────────────────────┘   │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │ 3. Degrees (direct count)                            │   │
│  │    - in_degree = count of incoming edges             │   │
│  │    - out_degree = count of outgoing edges            │   │
│  └──────────────────────────────────────────────────────┘   │
│                                                              │
│  Store in GraphMetrics dataclass                             │
└──────────────────────────────────────────────────────────────┘
      │
      ▼ GraphMetrics
┌──────────────────────────────────────────────────────────────┐
│  STEP 5: BUILD ANALYSIS DATAFRAME                            │
├──────────────────────────────────────────────────────────────┤
│  For each node in graph:                                     │
│    Create NodeAnalysis(                                      │
│      node=node_id,                                           │
│      pagerank=metrics.pagerank[node],                        │
│      authority=metrics.authorities[node],                    │
│      hub=metrics.hubs[node],                                 │
│      in_degree=metrics.in_degree[node],                      │
│      out_degree=metrics.out_degree[node]                     │
│    )                                                         │
│                                                              │
│  Convert to pd.DataFrame                                     │
│  Sort by pagerank (descending)                               │
│  Reset index                                                 │
│                                                              │
│  Output: ranking_df (all nodes with metrics)                 │
└──────────────────────────────────────────────────────────────┘
      │
      ▼ ranking_df
┌──────────────────────────────────────────────────────────────┐
│  STEP 6: SAVE TOP-K CSV                                      │
├──────────────────────────────────────────────────────────────┤
│  topk_df = ranking_df.head(topk)  # topk=20                  │
│  topk_df.to_csv("out/top_20_pagerank.csv", index=False)      │
│                                                              │
│  Output CSV columns:                                         │
│    node, pagerank, authority, hub, in_degree, out_degree    │
└──────────────────────────────────────────────────────────────┘
      │
      ▼
┌──────────────────────────────────────────────────────────────┐
│  STEP 7: EXTRACT SUBGRAPH (Top-K + 1-hop neighbors)          │
├──────────────────────────────────────────────────────────────┤
│  sub_adapter, _ = adapter.extract_subgraph_topk_1hop(top_n=50)
│                                                              │
│  Inside extract_subgraph_topk_1hop:                          │
│    1. top_nodes = ranking_df['node'].iloc[:50]              │
│    2. sub_nodes = set(top_nodes)                             │
│    3. For each node in top_nodes:                            │
│       ├─ Add all predecessors (incoming)                     │
│       └─ Add all successors (outgoing)                       │
│    4. sub_graph = original_graph.subgraph(sub_nodes)         │
│    5. Create new NetworkXGraphAdapter(sub_graph)             │
│    6. Return (sub_adapter, original_ranking_df)              │
│                                                              │
│  Result: Smaller graph focused on authority nodes           │
│  Size: typically 300-500 nodes (for 50 top + neighbors)      │
└──────────────────────────────────────────────────────────────┘
      │
      ▼ sub_adapter (NetworkXGraphAdapter)
┌──────────────────────────────────────────────────────────────┐
│  STEP 8: VISUALIZE SUBGRAPH (2 strategies)                   │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  For each visualizer in [PyvisVisualizer, MatplotlibViz]:   │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │ PyvisVisualizer: Interactive HTML                    │   │
│  │ ─────────────────────────────────────────────────    │   │
│  │ 1. Get ranking_df from sub_adapter                   │   │
│  │ 2. Get nx.DiGraph from sub_adapter                   │   │
│  │ 3. Create Network (height=900px, width=100%)         │   │
│  │ 4. For each node:                                    │   │
│  │    ├─ size = 40 * pagerank (bigger = higher PR)      │   │
│  │    ├─ title = hover tooltip (node, PR, in_degree)    │   │
│  │    └─ net.add_node()                                 │   │
│  │ 5. For each edge: net.add_edge()                     │   │
│  │ 6. Enable physics: true (auto-layout)                │   │
│  │ 7. net.save_graph("explanatory_subgraph.html")       │   │
│  │                                                      │   │
│  │ Output: Interactive visualization                    │   │
│  │         - Drag nodes                                 │   │
│  │         - Zoom/pan                                   │   │
│  │         - Hover for info                             │   │
│  └──────────────────────────────────────────────────────┘   │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │ MatplotlibVisualizer: Static PNG                     │   │
│  │ ──────────────────────────────────────────────────   │   │
│  │ (only if nodes <= 500)                               │   │
│  │                                                      │   │
│  │ 1. Get ranking_df and nx.DiGraph                     │   │
│  │ 2. pos = spring_layout(k=0.15, iterations=100)       │   │
│  │ 3. For each node:                                    │   │
│  │    └─ size = 200 + 3000 * pagerank                   │   │
│  │ 4. Draw nodes (sized by PageRank)                    │   │
│  │ 5. Draw edges (alpha=0.3, transparent)               │   │
│  │ 6. Draw labels (node IDs, font_size=8)               │   │
│  │ 7. plt.savefig("explanatory_subgraph.png", dpi=200)  │   │
│  │                                                      │   │
│  │ Output: Static image for reports                     │   │
│  └──────────────────────────────────────────────────────┘   │
│                                                              │
└──────────────────────────────────────────────────────────────┘
      │
      ▼
┌──────────────────────────────────────────────────────────────┐
│  STEP 9: DONE                                                │
├──────────────────────────────────────────────────────────────┤
│  Print summary:                                              │
│    ✓ Loaded 1000 edges                                       │
│    ✓ Saved Top-20 to CSV                                     │
│    ✓ Subgraph: X nodes, Y edges                              │
│    ✓ Saved HTML visualization                                │
│    ✓ Saved PNG visualization                                 │
│    ✓ Done. Outputs in "out/" directory                       │
│                                                              │
│  Returns: ranking_df (all nodes with metrics)                │
└──────────────────────────────────────────────────────────────┘
      │
      ▼
    END

OUTPUT FILES:
  out/top_20_pagerank.csv          (Top-K rankings)
  out/explanatory_subgraph.html    (Interactive visualization)
  out/explanatory_subgraph.png     (Static visualization)
```

---

## 5. DEPENDENCY INJECTION FLOW

```
┌────────────────────────────────────────────────────────────────────┐
│              DEPENDENCY INJECTION: Constructor Pattern              │
└────────────────────────────────────────────────────────────────────┘

WebGraphAnalyzer is created with injected dependencies:

    reader = SimpleEdgeReader()  ◄── Dependency 1
    visualizers = [              ◄── Dependency 2
        PyvisVisualizer(),
        MatplotlibVisualizer()
    ]
    
    analyzer = WebGraphAnalyzer(
        edge_reader=reader,
        graph_adapter_class=NetworkXGraphAdapter,  ◄── Dependency 3
        visualizers=visualizers
    )


BENEFIT: Easy to swap implementations without changing WebGraphAnalyzer:

    # Original
    reader = SimpleEdgeReader()
    
    # Swap to new reader (same interface)
    reader = SnowballEdgeReader()
    # WebGraphAnalyzer doesn't change!
    
    # Add new visualizer (implements GraphVisualizer)
    visualizers = [PyvisVisualizer(), NewD3Visualizer()]
    # WebGraphAnalyzer handles it automatically!
```

---

## 6. DATA FLOW THROUGH SYSTEM

```
┌────────────────────────────────────────────────────────────────────┐
│                     DATA TRANSFORMATION PIPELINE                   │
└────────────────────────────────────────────────────────────────────┘

Raw File (web-Stanford.txt)
  │
  │ [1000 lines, each: "src dst"]
  │
  ▼
EdgeReader.read()
  │
  │ Parse, filter comments, extract tuples
  │
  ▼
InternalGraphRepresentation
  │
  │ edges: [(1, 6548), (1, 15409), ..., (280935, X)]
  │
  ▼
NetworkXGraphAdapter.__init__()
  │
  │ Convert to nx.DiGraph data structure
  │
  ▼
nx.DiGraph (internal state)
  │
  │ Nodes: 1, 6548, 15409, ..., 280935 (auto-created)
  │ Edges: 1000 directed edges
  │
  ▼
compute_metrics()
  │
  ├─► PageRank: Dict[node → float]
  ├─► HITS: Dict[node → float] (hubs & authorities)
  └─► Degrees: Dict[node → int] (in & out)
      │
      ▼
    GraphMetrics (aggregated)
      │
      ▼
get_dataframe_analysis()
  │
  │ Convert metrics to pandas DataFrame
  │ Sort by PageRank descending
  │
  ▼
pd.DataFrame: ranking_df
  ┌─────────────────────────────────────────┐
  │ node    pagerank  authority  hub  in out│
  ├─────────────────────────────────────────┤
  │ 2       0.0829    0.00554    0.39 31  31│
  │ 76448   0.0067    0.00110    0.00 3   3 │
  │ 13      0.0067    0.00088    0.00 3   3 │
  │ ...                                     │
  └─────────────────────────────────────────┘
      │
      ├──► Save to CSV (top_20_pagerank.csv)
      │
      └──► extract_subgraph_topk_1hop()
           │
           │ Filter to Top-50 + neighbors
           │
           ▼
          InternalGraphRepresentation (subgraph)
           │
           ▼
          NetworkXGraphAdapter (subgraph)
           │
           ├──► PyvisVisualizer
           │    │
           │    │ Extract metrics, build Network object
           │    │
           │    ▼
           │    explanatory_subgraph.html
           │
           └──► MatplotlibVisualizer
                │
                │ Spring layout, draw with matplotlib
                │
                ▼
                explanatory_subgraph.png
```