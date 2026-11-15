import sys
import numpy as np
import pandas as pd
from scipy import stats
import networkx as nx
from attacksim import riskLogistic
from multiround import ROBUSTNESS
from networkconstruction import buildGraph #imports
sys.stdout.reconfigure(encoding="utf-8")


SIM_FILE = "output/similarity_matrix.csv"
SHARES_FILE = "output/bank_sector_shares.csv"
MAIN_FILE = "output/reach_exposure_main.csv"
PARAMS_FILE = "output/run_parameters.csv"
REPORT_FILE = "output/results_report.md"
OUT_FILE = "output/extra_checks.csv"
ROUNDS_FILE = "output/cascade_rounds_main.csv"
RQ3_FILE = "output/rq3_correlations.csv"

REAL_ESTATE = "12" #nace code 12 = L real estate activities
STEEPNESS = 10 #same as multiround
TAU_PCT = 90
CONTROLS = ["log_total_assets", "cet1_ratio", "direct_reach"]
CENTRALITIES = ["weighted_degree", "eigenvector", "pagerank", "betweenness"]


def upperValues(mat):
    i, j = np.triu_indices(len(mat), k=1) #each pair once, no diagonal
    return mat[i, j]

def medianCosine(shares):
    X = shares.div(shares.sum(axis=1), axis=0).fillna(0).values #back to shares after dropping a column
    norms = np.linalg.norm(X, axis=1)
    norms[norms == 0] = 1 #stops dividing by zero
    C = (X @ X.T) / np.outer(norms, norms)
    return float(np.median(upperValues(C)))

def partialSpearman(data, x, y, controls):
    ranks = data[[x, y] + controls].rank()
    Z = np.column_stack([np.ones(len(ranks)), ranks[controls].values]) #intercept + control ranks
    resX = ranks[x].values - Z @ np.linalg.lstsq(Z, ranks[x].values, rcond=None)[0]
    resY = ranks[y].values - Z @ np.linalg.lstsq(Z, ranks[y].values, rcond=None)[0]
    r = float(np.corrcoef(resX, resY)[0, 1])
    df = len(ranks) - 2 - len(controls)
    t = r * np.sqrt(df / (1 - r ** 2))
    p = float(2 * stats.t.sf(abs(t), df)) #two sided
    return r, p, len(ranks)

def fmtP(p):
    return "<0.001" if p < 0.0005 else f"{p:.3f}"

def main():
    sim = pd.read_csv(SIM_FILE, index_col=0)
    S = sim.values.astype(float)
    np.fill_diagonal(S, 0.0)
    mainT = pd.read_csv(MAIN_FILE).set_index("LEI_Code")
    params = pd.read_csv(PARAMS_FILE)
    p = params[(params["run"] == "main") & (params["variant"] == "base")].iloc[0]
    rows = []

    # zero reach banks vs banks with no close lookalike
    F = riskLogistic(S, midpoint=p["s0"], steepness=STEEPNESS)
    np.fill_diagonal(F, 0.0)
    maxRisk = pd.Series(F.max(axis=1), index=sim.index) #biggest risk any one bank could get from a single trigger
    noLookalike = set(maxRisk[maxRisk < p["tau"]].index)
    zeroReach = set(mainT[mainT["total_reach"] == 0].index)
    sCut = np.percentile(upperValues(S), TAU_PCT) #same threshold on the similarity scale
    rows.append({"check": "zero_reach_equals_no_lookalike", "value": float(noLookalike == zeroReach),
                 "detail": f"{len(zeroReach)} zero reach banks, {len(noLookalike)} with no match above "
                           f"similarity {sCut:.4f}, {len(zeroReach & noLookalike)} in both"})

    # median similarity with and without real estate
    shares = pd.read_csv(SHARES_FILE, index_col=0)
    shares.columns = shares.columns.astype(str)
    rows.append({"check": "median_similarity_with_real_estate", "value": medianCosine(shares),
                 "detail": "should match s0 in run_parameters.csv"})
    rows.append({"check": "median_similarity_without_real_estate",
                 "value": medianCosine(shares.drop(columns=REAL_ESTATE)),
                 "detail": "real estate dropped, shares re-normalised"})
    rows.append({"check": "real_estate_share_min", "value": float(shares[REAL_ESTATE].min()), "detail": ""})
    rows.append({"check": "real_estate_share_max", "value": float(shares[REAL_ESTATE].max()), "detail": ""})

    # rq3 again but only banks that start a cascade
    casc = mainT[mainT["direct_reach"] > 0]
    rho, pVal = stats.spearmanr(casc["direct_reach"], casc["indirect_reach"])
    rows.append({"check": "cascading_rho_direct_vs_indirect", "value": float(rho),
                 "detail": f"n = {len(casc)}, p {fmtP(pVal)}"})
    for cent in CENTRALITIES:
        r, pp, n = partialSpearman(casc, cent, "indirect_reach", CONTROLS)
        rows.append({"check": f"cascading_partial_{cent}", "value": r, "detail": f"n = {n}, p {fmtP(pp)}"})

    # h1, similarity vs total reach
    Sn = S.copy(); np.fill_diagonal(Sn, np.nan)
    simStats = pd.DataFrame({"mean_similarity": np.nanmean(Sn, axis=1),
                             "n_strong_links": (Sn >= p["strong_cutoff"]).sum(axis=1),
                             "max_similarity": np.nanmax(Sn, axis=1)}, index=sim.index)
    h1 = mainT.join(simStats)
    for sub, tag in [(h1, "all"), (h1[h1["direct_reach"] > 0], "cascading")]:
        for col in simStats.columns:
            rho, pVal = stats.spearmanr(sub[col], sub["total_reach"])
            rows.append({"check": f"h1_{tag}_{col}_vs_total_reach", "value": float(rho),
                         "detail": f"n = {len(sub)}, p {fmtP(pVal)}"})

    # largest eigenvalue of the f(s) matrix on strong links only
    strong = S >= p["strong_cutoff"] #diagonal of S is already 0 so never strong
    W = F * strong
    np.fill_diagonal(W, 0)
    specRad = float(np.max(np.abs(np.linalg.eigvalsh(W)))) #W is symmetric
    rows.append({"check": "spectral_radius_f_strong", "value": specRad,
                 "detail": f"f(s) on {int(strong.sum() // 2)} strong links, zero diagonal"})

    # save results
    out = pd.DataFrame(rows)
    out.to_csv(OUT_FILE, index=False)
    print(out.to_string(index=False))

    # add to the end of the report, replacing an old extra checks section if its there
    with open(REPORT_FILE, encoding="utf-8") as f:
        report = f.read().split("\n## Extra checks")[0].rstrip("\n")
    lines = ["", "", "## Extra checks", "", "| Check | Value | Detail |", "|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['check']} | {r['value']:.4f} | {r['detail']} |")
    with open(REPORT_FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write(report + "\n".join(lines) + "\n")
    print(f"\nSaved {OUT_FILE} and added the section to {REPORT_FILE}")

    # numbers quoted in the write-up, printed only, not saved
    print("\n--- write-up number checks ---")
    names = mainT["Name"]

    # triggers with reach above 1, and banks distressed in every one of the others' cascades
    rounds = pd.read_csv(ROUNDS_FILE, index_col=0)
    hit = rounds.values > 0
    big = hit.sum(axis=1) > 1
    share = pd.Series([hit[big & (np.arange(len(hit)) != j), j].mean() for j in range(len(hit))], index=rounds.index)
    full = share[share == 1].index
    print(f"K1: {big.sum()} triggers with total reach above 1, {len(full)} banks distressed in 100% of the others' cascades")
    for lei in full:
        print(f"      {names[lei]} (exposure {mainT.loc[lei, 'exposure']}, total reach {mainT.loc[lei, 'total_reach']})")

    # rq2 spearmans, cascading banks only
    def cascRho(other, measure):
        common = casc.index.intersection(other.index)
        return stats.spearmanr(mainT.loc[common, measure], other.loc[common, measure])[0], len(common)
    for variant in ["linear", "convex", "single"]:
        other = pd.read_csv(f"output/variants/main_{variant}.csv").set_index("LEI_Code")
        measures = ["total_reach", "exposure"] if variant == "single" else ["total_reach", "indirect_reach", "exposure"]
        print(f"K2: {variant}: " + ", ".join(f"{m} {cascRho(other, m)[0]:.3f}" for m in measures) + f" (n = {len(casc)})")
    for run in ROBUSTNESS:
        if run == "complete_centrality": #cascade same as main
            continue
        other = pd.read_csv(f"output/robustness/{run}.csv").set_index("LEI_Code")
        (rReach, n), (rExp, _) = cascRho(other, "total_reach"), cascRho(other, "exposure")
        print(f"K2: main vs {run}: total_reach {rReach:.3f}, exposure {rExp:.3f} (n = {n})")

    # size vs reach
    rho, pVal = stats.spearmanr(mainT["log_total_assets"], mainT["total_reach"])
    print(f"K3: log_total_assets vs total_reach rho {rho:.3f}, p {pVal:.4f} (n = {len(mainT)})")

    # K4 similarity vs indirect reach, raw and partial
    for col in ["mean_similarity", "n_strong_links"]:
        rho, pVal = stats.spearmanr(h1[col], h1["indirect_reach"])
        r, pp, n = partialSpearman(h1, col, "indirect_reach", CONTROLS)
        print(f"K4: {col} vs indirect_reach raw {rho:.3f} (p {fmtP(pVal)}), partial {r:.3f} (p {fmtP(pp)}), n = {n}")

    # complete centrality run uses the main cascade
    cols = ["direct_reach", "indirect_reach", "total_reach", "rounds", "exposure"]
    comp = pd.read_csv("output/robustness/complete_centrality.csv").set_index("LEI_Code")
    rq3 = pd.read_csv(RQ3_FILE)
    partials = rq3[rq3["run"] == "complete_centrality"].set_index("centrality")["partial_rho"]
    print(f"K5: cascade same as main: {comp[cols].equals(mainT.loc[comp.index, cols])}, partials "
          + ", ".join(f"{c} {partials[c]:.3f}" for c in CENTRALITIES))

    # link weights are raw similarity
    simG = sim.copy()
    simG.columns = simG.index
    G = buildGraph(simG, p["strong_cutoff"])
    maxDiff = max(abs(d["weight"] - simG.loc[a, b]) for a, b, d in G.edges(data=True))
    print(f"K6: max gap between edge weight and similarity {maxDiff:.1e} (0 = weights are similarity, not f(s))")

    # connected components of the strong-link network
    comps = sorted(nx.connected_components(G), key=len, reverse=True)
    print(f"K7: {G.number_of_edges()} strong links, component sizes {[len(c) for c in comps]}")
    for c in comps[1:]:
        print(f"      {', '.join(names[lei] for lei in c)}")


if __name__ == "__main__":
    main()