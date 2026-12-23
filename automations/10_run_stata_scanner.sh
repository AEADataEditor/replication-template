#!/bin/bash
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2022-2026 Lars Vilhuber and contributors.
# Author(s): Lars Vilhuber
# Licensed under the BSD 3-Clause License; see the LICENSE file at the repository root.

#set -ev

[[ "$SkipProcessing" == "yes" ]] && exit 0
[[ "$ProcessStata" == "no" ]] && exit 0

# Define the $pythonbin variable based on the operating system using a case statement
case "$(uname -o)" in
  Msys)
    pythonbin="python"
    ;;
  *)
    [[ -z $pythonbin ]] && pythonbin="python3"
    ;;
esac

if [ -z "$1" ]
then
cat << EOF2
$0 (directory)

where (directory) could be the openICPSR ID, Zenodo ID, etc., or a separate
directory containing files from outside the deposit (e.g., restricted data).
EOF2
exit 2
fi
directory=$1

if [ ! -d "$directory" ]
then
  echo "$directory not a directory"
  exit 2
fi

if [ ! -d generated ]
then
  mkdir generated
fi

# Skip entirely when the deposit contains no Stata code
if [ -z "$(find "$directory" -type f \( -iname '*.do' -o -iname '*.ado' \) -print -quit)" ]
then
  echo "No Stata files found in $directory; skipping Stata scan."
  rm -f generated/candidatepackages.* generated/stata-scanner.log
  exit 0
fi

# Run the Stata scanner (tools/scan_stata_packages.do) from the repository root.
# In CI we are already inside the Stata container; elsewhere use Docker.
CI=${CI-$CODESPACES}
if [[ $(hostname) == *.biohpc.cornell.edu ]]
then
  echo "Processing on BioHPC"
  CI=true
  module load stata || exit 2
fi

dofile=tools/scan_stata_packages.do
logfile=scan_stata_packages.log
rm -f $logfile

if [ "$CI" == "true" ]
then
  stata-mp -q -b do $dofile "$directory"
else
  STATALIC=${STATALIC:-$(find "$HOME/Dropbox/" -name stata.lic.18 2>/dev/null | tail -1)}
  if [[ -z $STATALIC ]]
  then
    echo "Could not find Stata license (set STATALIC)"
    exit 2
  fi
  docker run --rm \
    -v "${STATALIC}":/usr/local/stata/stata.lic \
    -v "$(pwd)":/project -w /project \
    dataeditors/stata18:${stata18version:-latest} -q -b do $dofile "$directory"
fi

# Collect results in generated/ and keep the repository root clean
[ -f $logfile ] && mv $logfile generated/stata-scanner.log
for ext in xlsx csv
do
  [ -f "$directory/candidatepackages.$ext" ] && mv "$directory/candidatepackages.$ext" generated/
done
[ -f generated/candidatepackages.csv ] && $pythonbin tools/csv2md.py generated/candidatepackages.csv

# Short summary instead of the full Stata log
if [ -f generated/candidatepackages.csv ]
then
  echo "Stata scan: $(( $(wc -l < generated/candidatepackages.csv) - 1 )) candidate package(s); see generated/candidatepackages.md"
else
  echo "Stata scan produced no candidatepackages.csv; last lines of the log:"
  [ -f generated/stata-scanner.log ] && tail -15 generated/stata-scanner.log
fi
