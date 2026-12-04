# Reproducing a family study

## Prepare and verify both environment routes

For every supported platform record the OS, architecture, system C library (where applicable), and exact tool versions. Prepare separate analysis and plotting environments when the two stacks have different requirements. For each, retain the intent YAML with channels and package names, a platform-specific explicit Conda lock, and a SHA-256 manifest for all files transferred. Inspect lock URLs for private channels and credentials before sharing.

On the build host, for each environment, set BUILD_PREFIX to its installed prefix and provide conda-pack in the packaging environment. Use a fresh output directory:

```sh
conda list -p "$BUILD_PREFIX" --explicit > packages.explicit.txt
conda-pack -p "$BUILD_PREFIX" -o environment.tar.gz
sha256sum packages.explicit.txt environment.tar.gz > SHA256SUMS
```

For the online test, verify the distributed lock against its trusted checksum. On a compatible host with Conda installed, start with an empty package cache and a fresh prefix:

```sh
CONDA_PKGS_DIRS="$EMPTY_CACHE" conda create -y -p "$ONLINE_PREFIX" --file packages.explicit.txt
```

For the offline test, copy the archive, explicit lock and trusted checksum manifest to a compatible host. Use an empty shell environment, a fresh home directory, system-only PATH and a new, permanent prefix. Disable network access during the test or record the actual proxy/offline settings if isolation is partial. With both files and their trusted manifest in the current directory:

```sh
sha256sum -c SHA256SUMS
mkdir "$OFFLINE_PREFIX"
tar -xzf environment.tar.gz -C "$OFFLINE_PREFIX"
( . "$OFFLINE_PREFIX/bin/activate"; conda-unpack )
```

Use the restored prefix's interpreter and tools for a functional analysis and a rendered plot. Check the installed executable paths, versions, numeric outputs and actual plot files. Record which environment route produced each receipt. A Linux archive requires a compatible Linux host. Rebuild and retest separately for another architecture.

## Release one figure with its evidence

For each figure supply the exact plotted source table, a script or notebook runnable from that table, required assets, a command with input/output paths, editable vector graphics where appropriate, a publication-resolution raster, and an English legend. Register panel IDs and filenames. In the legend specify the biological unit, meaning of marks, sample sizes, callable denominator, filters and statistic. In a source table preserve exclusions, unknowns and denominators needed to reconstruct the plotted quantity.

Prepare Chinese and English Methods and Results using the same versioned table. Methods identify the reference, software, thresholds, decision units and handling of missing evidence. Results give observed counts with denominators, identify which panels support each comparison, and limit inference to the assayed materials. Compare the bilingual text to the unrounded source numbers. If an endpoint has no callable material, report it as unassessed in both languages.

### Reproduce a published whole-figure design

When asked to reproduce a published whole-figure design with new data, identify one source figure and review the original artwork, caption and Methods together. Follow its panel order and record the statistical unit, denominator, method, thresholds and estimability for each panel. Record any disagreement between the artwork, caption and Methods, and explain which definition is used. Label substituted units, methods or panels and any comparison the data cannot support. Review the complete source figure beside the rebuilt figure, including marks, axes, legends and panel order. Cite the publication and exact figure or PDF page, and follow the source license when including original artwork in a deliverable.

Give source requirements stable task IDs and link each delivered panel to its plotted source, script, English legend, and Methods or Results section through the [evidence manifest](delivery-audit.md#link-source-tasks-to-delivered-figures). Record each methodological choice between the source locator and output, including substitutions and unresolved requirements. Pin the input cohort, reference and annotation, group assignment procedure, panel source and plotting script by version and digest, then verify the actual delivered files against the manifest. Keep the release manifest, its audit receipt and the exact rebuild command with the deliverable.

## Accept a cold start

Choose an independent operator or clean host with no checkout, private databases, inherited environment or generated output. Give the operator the distribution, input contract, supported platform and published commands. Identify external inputs by assembly version and checksum and record any that cannot be obtained. Test a small representative analysis and a figure using their normal entry points. Match stable IDs, counts, callable denominators and exclusions to predeclared expectations. For figures, compare the underlying numbers and open the vector and raster at final dimensions to inspect layout and labels. Byte hashes establish transfer integrity. Variable rendering metadata can require content-level comparison.

Retain an acceptance receipt recording package digest, input and environment versions, exact commands, exit codes, compared outputs and remaining untested endpoints. The synthetic tests in this skill exercise the shipped Python helpers. Each distributed study still needs its own end-to-end and environment acceptance.
