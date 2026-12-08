#!/usr/bin/env bash

set -euo pipefail

if [[ $# -ne 3 ]]; then
    echo "Usage: $0 <folder> <search_string> <replacement_string>"
    exit 1
fi

FOLDER="$1"
SEARCH="$2"
REPLACE="$3"
LOGFILE="replacement.log"

if [[ ! -d "$FOLDER" ]]; then
    echo "Error: folder '$FOLDER' does not exist."
    exit 1
fi

if ! perl -MText::CSV -e 1 2>/dev/null; then
    echo "Error: Perl Text::CSV module is missing."
    echo "Install it with: sudo apt install libtext-csv-perl"
    exit 1
fi

: > "$LOGFILE"

export SEARCH REPLACE LOGFILE

find "$FOLDER" -type f -name '*.csv' -print0 |
while IFS= read -r -d '' file; do
    echo "Processing: $file"

    FILE="$file" perl -MText::CSV -e '
        use strict;
        use warnings;

        my $search = $ENV{SEARCH};
        my $replace = $ENV{REPLACE};
        my $file = $ENV{FILE};
        my $log = $ENV{LOGFILE};

        my $csv = Text::CSV->new({
            binary => 1,
            auto_diag => 1,
        });

        open my $in, "<:encoding(utf8)", $file or die $!;
        open my $out, ">:encoding(utf8)", "$file.tmp" or die $!;

        my $header = $csv->getline($in);
        die "Missing CSV header in $file\n" unless $header;

        $csv->print($out, $header);
        print $out "\n";

        my %changed;

        while (my $row = $csv->getline($in)) {
            for my $i (0 .. $#$row) {
                if (index($row->[$i], $search) >= 0) {
                    $changed{$header->[$i] // "Column_$i"} = 1;
                    $row->[$i] = $replace;
                }
            }

            $csv->print($out, $row);
            print $out "\n";
        }

        close $in;
        close $out;

        rename "$file.tmp", $file or die "Cannot replace $file: $!";

        if (%changed) {
            open my $logfh, ">>", $log or die $!;

            print $logfh "File: $file\n";

            print $logfh "  Column: $_\n"
                for sort keys %changed;

            print $logfh "\n";
            close $logfh;
        }
    '
done

echo "Done! Replacement log: $LOGFILE"
