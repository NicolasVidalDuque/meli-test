#!/usr/bin/env python3
"""
web_graph_analysis.py

Full pipeline for:
- reading SNAP web-Stanford.txt (or sampling it),
- creating directed graph,
- computing PageRank, HITS, degree metrics,
- extracting Top-K nodes and their 1-hop neighborhood subgraph,
- saving Top-20 CSV,
- interactive visualization (pyvis),
- optional Independent Cascade propagation simulation.

Dataset Format:
    # Directed graph: web-Stanford.txt 
    # Stanford web graph from 2002
    # Nodes: 281903 Edges: 2312497
    # FromNodeId	ToNodeId
    1	6548
    1	15409
    ...

Usage examples:
    python v0.py --input ../data/web-Stanford.txt --max-edges 50000 --topk 20 --sub_k 50
    python v0.py --input ../data/web-Stanford.txt --max-edges 100000 --topk 50 --sub_k 100 --simulate
    python v0.py --input ../data/web-Stanford.txt --sampling snowball --max-edges 50000
"""

import argparse
import networkx as nx
import pandas as pd
import numpy as np
from tqdm import tqdm
from pyvis.network import Network
import random
import csv
import os
import matplotlib.pyplot as plt
from typing import Dict, List, Tuple, Set, Union

# -------------------------
# Utilities: reading the SNAP file with two sampling strategies
# -------------------------
def read_edges_stop_at(file_path: str, max_edges: int = 50000) -> List[Tuple[str, str]]:
    """
    Read edges up to a specified limit from a SNAP-like edge list file.

    Summary:
        Efficiently sample a large edge list by reading sequentially and stopping
        once a fixed number of edges have been collected. This avoids loading the
        entire file into memory when only a subset is needed.

    Inputs:
        file_path (str): Filesystem path to the edge list (SNAP format).
        max_edges (int): Maximum number of edges to collect.

    Outputs:
        List[tuple[str, str]]: Collected edges as (source, destination) string pairs.

    Exceptions:
        May raise FileNotFoundError or OSError if the file cannot be opened.
    """
    edges: List[Tuple[str, str]] = []
    with open(file_path, "r", encoding="utf8", errors="ignore") as f:
        for line in f:
            line_str: str = line
            if line_str.startswith("#") or line_str.strip() == "":
                continue
            parts: List[str] = line_str.split()
            if len(parts) < 2:
                continue
            src: str = parts[0]
            dst: str = parts[1]
            edges.append((src, dst))
            if len(edges) >= max_edges:
                break
    return edges

def snowball_sampling(file_path: str, start_node: Union[str, None] = None, max_edges: int = 50000) -> List[Tuple[str, str]]:
    """
    Snowball sampling (BFS-like): read file once building adjacency index on disk-memory tradeoff.
    Approach:
      - If start_node is None: pick first edge's src as seed.
      - Iterate file to build a mapping of adjacency for nodes discovered (limited memory).
      - Continue expanding frontier until we hit max_edges or no more neighbors.
    This implementation reads the full file into an edge list first (can be heavy) then explores.
    For huge files implement streaming indexing or use graph libraries that support disk-backed graphs.
    """
    # First pass: collect edges (but stop if too many)
    all_edges: List[Tuple[str, str]] = []
    with open(file_path, 'r', encoding='utf8', errors='ignore') as f:
        for line in f:
            if line.startswith('#') or line.strip() == '':
                continue
            a: str
            b: str
            a, b = line.split()[:2]
            all_edges.append((a, b))
            if len(all_edges) >= 5_000_000:  # safety guard when file is huge; adjust as needed
                break

    # Build adjacency dict for quick neighbor lookup
    adj_out: Dict[str, List[str]] = {}
    for a, b in all_edges:
        adj_out.setdefault(a, []).append(b)

    # Start seed
    if not start_node:
        if all_edges:
            start_node = all_edges[0][0]
        else:
            raise RuntimeError("No edges found in file.")

    frontier: Set[str] = {start_node}
    visited: Set[str] = set(frontier)
    sampled_edges: List[Tuple[str, str]] = []
    while frontier and len(sampled_edges) < max_edges:
        new_frontier: Set[str] = set()
        for node in list(frontier):
            targets: List[str] = adj_out.get(node, [])
            for t in targets:
                sampled_edges.append((node, t))
                if t not in visited:
                    new_frontier.add(t)
                    visited.add(t)
                if len(sampled_edges) >= max_edges:
                    break
            if len(sampled_edges) >= max_edges:
                break
        frontier = new_frontier
    return sampled_edges

# -------------------------
# Graph construction + metric computation
# -------------------------
def build_graph_from_edges(edges: List[Tuple[str, str]]) -> nx.DiGraph:
    G: nx.DiGraph = nx.DiGraph()
    G.add_edges_from(edges)
    return G

def compute_metrics(G: nx.DiGraph, pagerank_tol: float = 1e-6, max_iter: int = 200, use_scipy: bool = False) -> Dict[str, Dict[str, float] | Dict[str, int]]:
    """
    Compute:
      - PageRank (dict: node -> score)
      - HITS (hubs, authorities)
      - In-degree, Out-degree
      - (optionally) Betweenness or closeness on smaller graphs
    
    Summary:
        Computes multiple centrality metrics for directed graphs. Uses robust error
        handling for HITS algorithm which can be numerically unstable on small or
        disconnected graphs.
    
    Inputs:
        G (nx.DiGraph): Directed graph to analyze.
        pagerank_tol (float): Tolerance for PageRank convergence.
        max_iter (int): Maximum iterations for iterative algorithms.
        use_scipy (bool): Whether to use scipy-based implementations (unused currently).
    
    Outputs:
        Dict[str, Dict[str, Union[float, int]]]: Dictionary containing pagerank, hubs,
            authorities, in_degree, and out_degree dictionaries.
    
    Exceptions:
        Catches convergence errors from PageRank and HITS, falling back to safer
        parameters or zero values if needed.
    """
    print("Nodes:", G.number_of_nodes(), "Edges:", G.number_of_edges())

    # PageRank
    print("Computing PageRank...")
    try:
        pr: Dict[str, float] = nx.pagerank(G, tol=pagerank_tol, max_iter=max_iter)
    except Exception as e:
        print("PageRank failed (will try a fallback):", e)
        pr = nx.pagerank(G, tol=1e-4, max_iter=500)

    # HITS (can be expensive and numerically unstable)
    print("Computing HITS (hubs & authorities)...")
    try:
        hubs: Dict[str, float]
        auth: Dict[str, float]
        hubs, auth = nx.hits(G, max_iter=200, tol=1e-8, normalized=True)
        
        # Check for negative values (indicates numerical instability)
        has_negative_hub: bool = any(v < 0 for v in hubs.values())
        has_negative_auth: bool = any(v < 0 for v in auth.values())
        
        if has_negative_hub or has_negative_auth:
            print("WARNING: HITS produced negative values (numerical instability).")
            print("Recomputing with adjusted parameters...")
            # Try with more relaxed tolerance and fewer iterations
            hubs, auth = nx.hits(G, max_iter=100, tol=1e-6, normalized=True)
            
            # If still negative, take absolute values and renormalize
            if any(v < 0 for v in hubs.values()) or any(v < 0 for v in auth.values()):
                print("Still has negatives after retry. Taking absolute values and renormalizing.")
                hubs = {k: abs(v) for k, v in hubs.items()}
                auth = {k: abs(v) for k, v in auth.items()}
                
                # Renormalize to sum to 1
                hub_sum: float = sum(hubs.values())
                auth_sum: float = sum(auth.values())
                if hub_sum > 0:
                    hubs = {k: v / hub_sum for k, v in hubs.items()}
                if auth_sum > 0:
                    auth = {k: v / auth_sum for k, v in auth.items()}
                    
    except Exception as e:
        print("HITS had numerical issues; returning zeros. Error:", e)
        hubs = {n: 0.0 for n in G.nodes()}
        auth = {n: 0.0 for n in G.nodes()}

    # Degrees
    indeg: Dict[str, int] = dict(G.in_degree())
    outdeg: Dict[str, int] = dict(G.out_degree())

    return {
        "pagerank": pr,
        "hubs": hubs,
        "authorities": auth,
        "in_degree": indeg,
        "out_degree": outdeg
    }

# -------------------------
# Aggregation and Top-K
# -------------------------
def build_ranking_table(metrics: Dict[str, Dict[str, Union[float, int]]]) -> pd.DataFrame:
    rows: List[Dict[str, Union[str, float, int]]] = []
    nodes: List[str] = list(metrics['pagerank'].keys())
    for n in nodes:
        rows.append({
            "node": n,
            "pagerank": metrics['pagerank'].get(n, 0.0),
            "authority": metrics['authorities'].get(n, 0.0),
            "hub": metrics['hubs'].get(n, 0.0),
            "in_degree": metrics['in_degree'].get(n, 0),
            "out_degree": metrics['out_degree'].get(n, 0)
        })
    df: pd.DataFrame = pd.DataFrame(rows)
    df = df.sort_values("pagerank", ascending=False).reset_index(drop=True)
    return df

# -------------------------
# Explanatory subgraph (Top-N + 1-hop)
# -------------------------
def extract_topn_1hop_subgraph(G: nx.DiGraph, ranking_df: pd.DataFrame, top_n: int = 50) -> nx.DiGraph:
    top_nodes: List[str] = ranking_df['node'].iloc[:top_n].tolist()
    sub_nodes: Set[str] = set(top_nodes)
    for n in top_nodes:
        sub_nodes.update(G.predecessors(n))
        sub_nodes.update(G.successors(n))
    subG: nx.DiGraph = G.subgraph(sub_nodes).copy()
    return subG

# -------------------------
# Visualization (pyvis + static)
# -------------------------
def visualize_pyvis(G_sub: nx.DiGraph, ranking_df: pd.DataFrame, output_html: str = "graph_sub.html", physics: bool = True) -> None:
    """
    Use PageRank to size nodes. Hover shows node ID, pagerank, in_degree.
    """
    net: Network = Network(height="900px", width="100%", directed=True, notebook=False)
    pr_scores: Dict[str, float] = dict(zip(ranking_df['node'], ranking_df['pagerank']))
    indeg: Dict[str, int] = dict(zip(ranking_df['node'], ranking_df['in_degree']))
    # For nodes in subgraph but not in ranking_df, get defaults
    for node in G_sub.nodes():
        pr: float = pr_scores.get(node, 0.0)
        idg: int = indeg.get(node, G_sub.in_degree(node))
        # size scaling for visibility
        size: float = max(6, 40 * (pr if pr > 0 else 0.0001))
        title: str = f"node: {node}<br>pagerank: {pr:.6f}<br>in_degree: {idg}"
        net.add_node(node, label=str(node), title=title, value=pr, size=size)

    for u, v in G_sub.edges():
        net.add_edge(u, v)

    net.set_options("""
    var options = {
      "nodes": {"borderWidth":1,"size":25},
      "physics": {"enabled": %s}
    }
    """ % ("true" if physics else "false"))
    net.save_graph(output_html)
    print(f"Interactive visualization saved to {output_html}")

def visualize_static_matplotlib(G_sub: nx.DiGraph, metrics: Dict[str, Dict[str, Union[float, int]]], out_png: str = "subgraph.png") -> None:
    """
    Small static visualization using matplotlib for quick view (only for <500 nodes).
    Nodes colored by pagerank quantiles and sized by in-degree.
    """
    n: int = G_sub.number_of_nodes()
    if n == 0:
        print("Subgraph empty; skipping static visualization.")
        return
    if n > 500:
        print("Too many nodes for static plot. Use pyvis html for interactive visualization.")
        return

    pos: Dict[str, Tuple[float, float]] = nx.spring_layout(G_sub, k=0.15, iterations=100)
    pr: Dict[str, float] = metrics['pagerank']
    in_deg: Dict[str, int] = dict(G_sub.in_degree())
    pr_list: List[float] = [pr.get(node, 0.0) for node in G_sub.nodes()]
    sizes: List[float] = [200 + 3000 * (pr.get(node, 0.0)) for node in G_sub.nodes()]

    plt.figure(figsize=(12, 9))
    nx.draw_networkx_nodes(G_sub, pos, node_size=sizes)
    nx.draw_networkx_edges(G_sub, pos, alpha=0.3)
    nx.draw_networkx_labels(G_sub, pos, font_size=8)
    plt.axis('off')
    plt.title("Subgraph visualization (static)")
    plt.savefig(out_png, bbox_inches='tight', dpi=200)
    plt.close()
    print("Saved static PNG to", out_png)


# -------------------------
# Main CLI
# -------------------------
def main() -> None:
    parser: argparse.ArgumentParser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="Path to web-Stanford.txt (SNAP) or similar edge list")
    parser.add_argument("--max-edges", type=int, default=5000, help="Max number of edges to read (simple truncation)")
    parser.add_argument("--sampling", choices=["stop", "snowball"], default="stop", help="Sampling method")
    parser.add_argument("--topk", type=int, default=20, help="How many top nodes to save to CSV")
    parser.add_argument("--sub_k", type=int, default=50, help="Top-K nodes to include when building explanatory subgraph")
    parser.add_argument("--out-dir", default="out", help="Output directory")
    parser.add_argument("--simulate", action="store_true", help="Run propagation simulation on subgraph seeds")
    args: argparse.Namespace = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    print("Sampling edges from", args.input)

    if args.sampling == "stop":
        edges: List[Tuple[str, str]] = read_edges_stop_at(args.input, max_edges=args.max_edges)
    else:
        edges = snowball_sampling(args.input, max_edges=args.max_edges)

    print(f"Loaded {len(edges)} edges.")
    G: nx.DiGraph = build_graph_from_edges(edges)

    metrics: Dict[str, Dict[str,float] | Dict[str, int]] = compute_metrics(G)
    ranking_df: pd.DataFrame = build_ranking_table(metrics)

    # Save Top-K
    topk_df: pd.DataFrame = ranking_df.head(args.topk)
    csv_path: str = os.path.join(args.out_dir, f"top_{args.topk}_pagerank.csv")
    topk_df.to_csv(csv_path, index=False)
    print("Saved Top-K pagerank to", csv_path)

    # Explanatory subgraph
    subG: nx.DiGraph = extract_topn_1hop_subgraph(G, ranking_df, top_n=args.sub_k)
    print("Explanatory subgraph nodes:", subG.number_of_nodes(), "edges:", subG.number_of_edges())

    # Visualize (interactive)
    html_path: str = os.path.join(args.out_dir, "explanatory_subgraph.html")
    visualize_pyvis(subG, ranking_df, output_html=html_path, physics=True)

    # Static fallback (small graphs)
    png_path: str = os.path.join(args.out_dir, "explanatory_subgraph.png")
    visualize_static_matplotlib(subG, metrics, out_png=png_path)

    # Optional propagation
    # if args.simulate:
    #     # seeds = top 1 pagerank nodes in the subgraph
    #     seeds: List[str] = topk_df['node'].iloc[:3].tolist()
    #     counts: np.ndarray = run_propagation_trials(subG, seeds, activation_prob=0.05, steps=10, trials=100)
    #     sim_csv: str = os.path.join(args.out_dir, "propagation_average_counts.csv")
    #     pd.DataFrame({"step": range(len(counts)), "avg_active": counts}).to_csv(sim_csv, index=False)
    #     print("Saved propagation results to", sim_csv)

    print("Done. Outputs in", args.out_dir)

if __name__ == "__main__":
    main()

# -------------------------
# Independent Cascade Simulation (Propagation)
# -------------------------
# def simulate_independent_cascade(G: nx.DiGraph, seeds: List[str], activation_prob: float = 0.1, steps: int = 10) -> List[Set[str]]:
#     """
#     Single-run Independent Cascade:
#     - seeds: iterable of initially active nodes
#     - activation_prob: base probability per edge (can be modified to use edge weights)
#     Returns list of sets: active nodes at each time step (t=0..T)
#     """
#     active: Set[str] = set(seeds)
#     newly_active: Set[str] = set(seeds)
#     timeline: List[Set[str]] = [set(active)]
#     for t in range(1, steps + 1):
#         next_new: Set[str] = set()
#         for u in newly_active:
#             for v in G.successors(u):
#                 if v in active:
#                     continue
#                 # probability could be modified by node attributes or edge weights
#                 if random.random() < activation_prob:
#                     next_new.add(v)
#         if not next_new:
#             timeline.append(set(active))
#             break
#         active.update(next_new)
#         newly_active = next_new
#         timeline.append(set(active))
#     return timeline

# def run_propagation_trials(G: nx.DiGraph, seeds: List[str], activation_prob: float = 0.05, steps: int = 10, trials: int = 100) -> np.ndarray:
#     """
#     Run multiple trials and compute average outbreak size per step.
#     Returns a dict: step -> average active count
#     """
#     counts: np.ndarray = np.zeros(steps + 1, dtype=float)
#     for i in range(trials):
#         timeline: List[Set[str]] = simulate_independent_cascade(G, seeds, activation_prob, steps)
#         for t in range(len(timeline)):
#             counts[t] += len(timeline[t])
#     counts /= trials
#     return counts