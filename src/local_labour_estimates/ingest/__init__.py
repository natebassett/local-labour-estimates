"""Download source data and save it, unchanged, to the raw data folder.

Each source gets its own module (for example ``nomis`` and, later, ``census``),
and all of them save through ``raw_store`` so every raw file is recorded the
same way. Cleaning and reshaping happen later in the pipeline, never here.
"""
