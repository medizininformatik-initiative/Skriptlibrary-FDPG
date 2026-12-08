#!/usr/bin/env bash

set -euo pipefail

if [[ $# -ne 3 ]]; then
    echo "Usage: $0 <folder> <search_string> <replacement_string>"
    exit 1
fi

FOLDER="$1"
SEARCH="$2"
REPLACE="$3"

if [[ ! -d "$FOLDER" ]]; then
    echo "Error: folder '$FOLDER' does not exist."
    exit 1
fi

SEARCH="$SEARCH" REPLACE="$REPLACE" find "$FOLDER" \
    -type f -name '*.csv' -print0 |
while IFS= read -r -d '' file; do
    echo "Processing: $file"

    SEARCH="$SEARCH" REPLACE="$REPLACE" perl -i -F',' -lane '
        BEGIN {
            $search = $ENV{"SEARCH"};
            $replace = $ENV{"REPLACE"};
        }

        for (@F) {
            $_ = $replace if index($_, $search) >= 0;
        }

        print join(",", @F);
    ' "$file"
done

echo "Done!"
