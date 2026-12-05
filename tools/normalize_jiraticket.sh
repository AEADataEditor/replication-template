#!/bin/bash
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026 Lars Vilhuber and contributors.
# Author(s): Lars Vilhuber
# Licensed under the BSD 3-Clause License; see the LICENSE file at the repository root.

# Defines normalize_jiraticket: turn a Jira ticket reference into a full
# AEAREP key before it reaches any Jira tool.
#
# Source this file; do not execute it:
#   . ./tools/normalize_jiraticket.sh
#   jiraticket=$(normalize_jiraticket "$jiraticket")
#
# Jira resolves a bare number such as 10338 as its INTERNAL issue ID, not as
# AEAREP-10338, so a bare number silently reads an unrelated case whenever the
# two collide (AEADataEditor/replication-template-development#177).
#
#   10338          -> AEAREP-10338
#   aearep-10338   -> AEAREP-10338
#   AEAREP-10338   -> AEAREP-10338
#   (empty)        -> (empty)
#   anything else  -> unchanged (surrounding whitespace removed)

normalize_jiraticket() {
    local _njt="${1:-}"
    _njt="${_njt#"${_njt%%[![:space:]]*}"}"
    _njt="${_njt%"${_njt##*[![:space:]]}"}"
    if [[ "$_njt" =~ ^[0-9]+$ ]]; then
        echo "AEAREP-$_njt"
    elif [[ "$_njt" =~ ^[Aa][Ee][Aa][Rr][Ee][Pp]-[0-9]+$ ]]; then
        echo "${_njt^^}"
    else
        echo "$_njt"
    fi
}
