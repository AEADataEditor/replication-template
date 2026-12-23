* SPDX-License-Identifier: BSD-3-Clause
* Copyright (c) 2021-2026 Lars Vilhuber and contributors.
* Author(s): Lars Vilhuber
* Licensed under the BSD 3-Clause License; see the LICENSE file at the repository root.

* Scan a deposit's Stata code for user-written packages (text-mining based).
*
* Usage (from the repository root, normally via automations/10_run_stata_scanner.sh):
*   stata-mp -q -b do tools/scan_stata_packages.do <deposit directory>
*
* Writes candidatepackages.{xlsx,csv} next to the scanned code; the automation
* moves them to generated/. The scanning code, package list, and stopwords are
* part of the packagesearch package, installed below from
* https://github.com/labordynamicsinstitute/Statapackagesearch

clear all
set more off

args codedir
if "`codedir'" == "" {
    di as error "usage: do scan_stata_packages.do <deposit directory>"
    exit 198
}
global codedir "`codedir'"

di "=== Stata scan: system ==="
di "Stata:     `c(stata_version)' (`c(flavor)'), born `c(born_date)'"
di "OS:        `c(os)' `c(osdtl)', `c(machine_type)', `c(processors)' processor(s)"
di "Scanning:  $codedir"

* Use only the system ado-path, so the scan does not depend on local installs
quietly adopath - PERSONAL
quietly adopath - SITE

* The current packagesearch, plus the SSC packages it needs.
* To test a fix, install from a branch instead:
*   net install packagesearch, from("https://raw.githubusercontent.com/labordynamicsinstitute/Statapackagesearch/issue-x/")
quietly {
    cap ado uninstall packagesearch
    net install packagesearch, from("https://labordynamicsinstitute.github.io/Statapackagesearch/")
    foreach pkg in fs filelist txttool {
        ssc install `pkg', replace
    }
    * after installing all packages, it may be necessary to index the mata libraries
    mata: mata mlib index
}

set maxvar 120000

packagesearch, codedir("$codedir") excelsave csvsave filesave
di "=== Stata scan: done ==="
