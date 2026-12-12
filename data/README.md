# Data setup

Download the SAS Transport dataset and codebook from the [CDC BRFSS 2025 page](https://www.cdc.gov/brfss/annual_data/annual_2025.html).

Unzip the downloads and place these files in this directory:

```text
data/
  LLCP2025.XPT
  codebook25_llcp-v2-508.html
```

The original local XPT filename has a trailing space. The reader accepts that name or `LLCP2025.XPT`; use exactly one unzipped XPT file in the input folder.

Alternatively, set `BRFSS_DATA_DIR` to the directory containing both files. The instructor's project-guidelines PDF is not needed to run the analysis.

Raw inputs are ignored by Git. The analysis checks codebook frequencies against the input data, so use the matching dataset and codebook release. `tables/source_manifest.json` records the input SHA-256 fingerprints used for the saved results.
