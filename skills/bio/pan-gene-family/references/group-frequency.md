# Frequency and plot contracts

Use the analysis unit and the detection rule described by the scientific question or source figure. A published subfamily, sequence-homology group (HG), orthologous gene group (OGG), supported tree branch, and syntenic DNA position have different IDs. Register each method, evidence version and assignment criterion even where assignments overlap. For OGGs, record the orthology method, reference species or ancestry context and unresolved relationships. Preserve source OGG IDs and group membership before counting. Sequence clustering, branching support, physical placement and orthology each answer a different question.

## Observed detection of HGs and supported branches

- **Eligible materials.** Freeze independent target materials before counting. Deduplicate technical assemblies and aliases by independent material ID, preserve subgroup and source, and exclude references used only for comparison. Use the full eligible count `N` for whole-panel observed detection and the relevant independent-material count for a subgroup analysis. An empty population has no frequency estimate.
- **Eligible member loci.** Begin with accepted family membership and declare any coding-integrity requirement. Keep family, material, source locus, representative transcript, sequence identity, exact group ID, and assignment evidence. A supported branch needs the registered tree/support threshold and a direct terminal or independently supported unique transfer. Keep unresolved or incompatible assignments visible. A clustering threshold, tree branch claim, or textual gene name requires its own provenance.
- **One detection per material and group.** Collapse accepted member loci to a single detection for each `family × unit × group_id × independent_material_id` with at least one qualifying member. Keep member-locus counts in a separate copy table, retaining supported tandem copies. If a group has 20 assigned loci across 12 of 40 materials, its observed detection is 12/40 = 30%.
- **Evidence coverage.** Show eligible, detected, checked without detection, unresolved assignment, and no detection opportunity. Keep a no-opportunity cell explicit when annotation, sequencing, or a supported branch assignment was unavailable. An implicit zero in a frozen count matrix records zero observed assignments. Retain a linked coverage or status table and use `unknown` when the reason for a zero cannot be recovered. Whole-panel P/N describes observed catalog detection. An opportunity-adjusted rate P/C requires an independently defined opportunity mask with all positives included, and is reported separately if C > 0. Show registered groups with zero assignments in the registry and specify whether zero-detection groups were excluded from figure class denominators.

## Observed and intact HG and OGG detection

Build both states from the accepted member table before summarizing. Observed detection asks whether any accepted member is assigned to the homology group. Intact detection asks whether any assigned member is an intact coding model. A disrupted model can yield observed detection with zero intact detections. Retain unknown coding status when an assigned member cannot be assessed and no other assigned member is known intact.

Use `material_id × group_id × endpoint` as the material detection key within each family, or retain both endpoints in separately named columns. A join keyed only by material and group can replace observed detection with the intact value even when rows and totals still look plausible. Preserve both endpoints, verify them against accepted members and coding states, and summarize each endpoint independently. The [keyed release audit](delivery-audit.md) detects missing or repeated endpoint keys and disagreements with the accepted member evidence.

## Configure thresholds and sensitivity

Use the backend's native configuration for the following declarations. The illustrative keys below describe the method contract. The portable CLI passes its existing command arguments and config path to the backend. Project profiles can supply their own registered schemes and thresholds.

```json
{
  "unit": "protein_homology_group",
  "grouping_version": "family_clustering_v3",
  "membership_layer": "accepted_member_loci",
  "detection": {
    "independent_material_key": "material_id",
    "denominator": "all_eligible_targets",
    "minimum_assigned_loci": 1,
    "opportunity_state_column": "assignment_opportunity"
  },
  "primary_scheme": "source_100_90_10",
  "schemes": {
    "source_100_90_10": [
      {"class": "core", "lo": "1", "hi": "1", "lo_closed": true, "hi_closed": true},
      {"class": "soft_core", "lo": "9/10", "hi": "1", "lo_closed": false, "hi_closed": false},
      {"class": "shell", "lo": "1/10", "hi": "9/10", "lo_closed": true, "hi_closed": true},
      {"class": "cloud", "lo": "0", "hi": "1/10", "lo_closed": true, "hi_closed": false}
    ]
  },
  "plot_levels": ["group", "member_locus", "material"]
}
```

For a supported-tree-branch analysis choose `supported_tree_branch` and register the tree ID, support statistic, minimum support, and allowed assignment routes. If a scheme is based on count, such as a private class of exactly one material, record that predicate directly instead of assigning a fixed percentage. Distinguish a named class from an assertion of conservation. Record source-defined interval edges and resolve overlaps into ordered or disjoint rules before application. Compare unrounded counts or rational fractions. For the example, a 20-material panel places 2/20 and 18/20 in shell and 20/20 in core. A specific rule for a truly unassessed endpoint is separate from numerical classification.

For each sensitivity scheme, hold the group assignments, member eligibility and population fixed. Save per-group P, N, primary and alternate classes, class transitions, and the numbers of groups and member loci in each class. If the grouping algorithm or support cutoff changes, report it as a separate grouping sensitivity, with group correspondence and assignment coverage. Document ascertainment if weaker assemblies or sparse branch assignment disproportionately affect a source or subgroup.

## Physical DNA and coding occupancy

Use an independently verified pan-locus as the unit. Preserve evidence for presence, absences in callable sequence, ambiguous placement and intervals with no opportunity. Use the target assembly, verified local flanks and coordinate/version checks. A family member can support a disrupted allele at a locus or a homologue without unique placement. Record sequence and intact coding states independently and retain copy number lower and upper bounds when necessary.

For each physical endpoint and population report `0 ≤ P ≤ C ≤ N`, `P/C` when `C > 0`, and `[P/N, (P + N − C)/N]` when `N > 0`. At a cutoff t, the confirmed high class requires the lower bound to be at least t. The confirmed low class requires the upper bound to be strictly below t. Otherwise the closed interval reaches across the boundary. For example, with N = 20 and C = 19, P = 18 gives [90%, 95%], which reaches the 95% boundary, while P = 19 gives [95%, 100%] and is confirmed at least 95%. Keep a zero-callability status when C = 0.

Pass the physical gate with the positioned locus-state table, duplicate- and gap-handling evidence, callable-mask checks and counts. Pass the observed gate with assigned memberships, independently counted materials, scheme edge checks and evidence coverage. A physical locus represented by two HGs contributes separate detections to the sequence-group analysis. A group present at two positions still contributes at most one material detection per group.

## Group-level plots and follow-up tables

- For group size and composition use one row per group, sorted by the declared variable. Show numbers of groups and numbers of member loci as separate denominators. Report registered, observed, assigned and unassigned counts as appropriate. In subgroup comparisons, preserve the number of eligible and covered materials per subgroup.
- Join follow-up evidence by exact `material_id × family × locus_id` and by representative transcript or sequence identity when needed. Apply the declared `group_id` assignment after validating the member join. Preserve unsupported joins, missing isoforms, unassigned loci and unmatched groups. Keep separate datasets and assay sources identifiable.
- For coding-divergence plots retain the accepted pair source, qualifying group assignment and estimability for each statistic. Summarize eligible pairs within group before category comparisons. Keep real zero estimates and unestimable ratios distinguishable. Report group count, pair count and contributing materials. A group detected in one material supplies no between-material pairs.
- For duplication plots keep the observed gene-level mode and its evidence, scored background and unassessed count. Use one member locus per unique member key for mode counts and show the eligible number of groups if the plotted unit is a group summary.
- For expression by class and tissue, verify the exact RNA material, assay, library and tissue. Keep measured zero, missing RNA and nonquantifiable loci distinct. Form one declared group measurement per material and assay before between-material comparisons. Report assayed materials, measured materials and eligible groups. Keep study-specific summaries when assay backgrounds differ.

The plot source table must carry the grouping, thresholds, material denominator, plotted unit, eligible observations and excluded or unresolved states. Compare figures to that table and keep it with the plotted output.
