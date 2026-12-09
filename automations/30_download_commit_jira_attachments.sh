#!/bin/bash
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026 Lars Vilhuber and contributors.
# Author(s): Lars Vilhuber
# Licensed under the BSD 3-Clause License; see the LICENSE file at the repository root.

#
# Download Jira attachments for the current case and commit them
#
# Usage: bash automations/30_download_commit_jira_attachments.sh [--list] [--filter PATTERN]
#
# Reads the Jira ticket ($jiraticket, else config.yml, normalized to a full
# AEAREP-NNNN key) and downloads all attachments
# to the repository root directory with their original filenames, then
# (unless --list was given) git-adds and commits any *.pdf/*.docx files.
#
# Options:
#   --list              List attachments without downloading or committing
#   --filter PATTERN    Only download files matching PATTERN (e.g., ".pdf", "manuscript")
#
# Environment:
#   JIRA_USERNAME   - Jira email address (required)
#   JIRA_API_KEY    - Jira API token (required)
#   jiraticket      - Jira ticket (optional; set by tools/resolve_jiraticket.sh)
#
# Examples:
#   bash automations/30_download_commit_jira_attachments.sh
#   bash automations/30_download_commit_jira_attachments.sh --list
#   bash automations/30_download_commit_jira_attachments.sh --filter manuscript
#   bash automations/30_download_commit_jira_attachments.sh --filter form

set -e

# Get script directory and repository root
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

# Parse command line arguments
LIST_ONLY=""
FILTER=""

while [[ $# -gt 0 ]]; do
    case $1 in
        --list|-l)
            LIST_ONLY="true"
            shift
            ;;
        --filter|-f)
            FILTER="$2"
            shift 2
            ;;
        -h|--help)
            echo "Usage: $0 [--list] [--filter PATTERN]"
            echo ""
            echo "Download Jira attachments for the current case and commit them."
            echo ""
            echo "Options:"
            echo "  --list              List attachments without downloading or committing"
            echo "  --filter PATTERN    Only download files matching PATTERN"
            echo ""
            echo "Examples:"
            echo "  $0"
            echo "  $0 --list"
            echo "  $0 --filter manuscript"
            exit 0
            ;;
        *)
            echo "Unknown option: $1" >&2
            echo "Use --help for usage information" >&2
            exit 1
            ;;
    esac
done

# Check for required environment variables
if [[ -z "${JIRA_USERNAME}" || -z "${JIRA_API_KEY}" ]]; then
    echo "Error: JIRA_USERNAME and JIRA_API_KEY environment variables must be set" >&2
    echo "Get your API token from: https://id.atlassian.com/manage-profile/security/api-tokens" >&2
    exit 1
fi

# Read Jira ticket from config.yml
CONFIG_FILE="${REPO_ROOT}/config.yml"

if [[ ! -f "${CONFIG_FILE}" ]]; then
    echo "Error: config.yml not found at ${CONFIG_FILE}" >&2
    exit 1
fi

. "${REPO_ROOT}/tools/normalize_jiraticket.sh"

# Prefer the ticket resolved by tools/resolve_jiraticket.sh, then config.yml.
JIRA_TICKET="${jiraticket:-}"
if [[ -z "${JIRA_TICKET}" ]]; then
    JIRA_TICKET=$(grep "^jiraticket:" "${CONFIG_FILE}" | awk '{print $2}' | tr -d ' ')
fi

# jiraticket may not have been set yet (e.g. pipeline was triggered with only
# openICPSRID, not jiraticket). Fall back to reverse-deriving it from Jira.
if [[ -z "${JIRA_TICKET}" ]]; then
    OPENICPSR_ID=$(grep "^openicpsr:" "${CONFIG_FILE}" | awk '{print $2}' | tr -d ' ')
    if [[ -n "${OPENICPSR_ID}" ]]; then
        echo "jiraticket not set in config.yml; looking it up from openICPSR ${OPENICPSR_ID}..."
        JIRA_TICKET=$(python3 "${REPO_ROOT}/tools/jira_find_task_by_icpsr.py" "${OPENICPSR_ID}" 2>/dev/null || true)
        if [[ -n "${JIRA_TICKET}" ]]; then
            sed -i "s/^jiraticket:.*/jiraticket: ${JIRA_TICKET}/" "${CONFIG_FILE}"
        fi
    fi
fi

# A bare number would be read by Jira as an internal issue ID (#177).
JIRA_TICKET=$(normalize_jiraticket "${JIRA_TICKET}")

if [[ -z "${JIRA_TICKET}" ]]; then
    echo "Error: jiraticket not found in config.yml and could not be derived from openICPSR" >&2
    exit 1
fi

echo "Jira ticket: ${JIRA_TICKET}"
echo ""

# Build arguments array for Python script
ARGS=("${JIRA_TICKET}" --output-dir "${REPO_ROOT}" --verbose)
[[ -n "${LIST_ONLY}" ]] && ARGS+=(--list)
[[ -n "${FILTER}" ]] && ARGS+=(--filter "${FILTER}")

# Run the Python script, capturing stdout so we know exactly which files
# were downloaded (the tool prints one "Downloaded: <filename>" line per
# file actually written, on stdout).
cd "${REPO_ROOT}"
PYTHON_OUTPUT="$(python3 "${REPO_ROOT}/tools/jira_download_attachments.py" "${ARGS[@]}")" || \
    echo "30_download_commit_jira_attachments: Warning - Failed to download Jira attachments"
echo "${PYTHON_OUTPUT}"

# Commit whatever was actually downloaded (skip in --list mode; nothing to commit there)
if [[ -z "${LIST_ONLY}" ]]; then
    DOWNLOADED_FILES=()
    while IFS= read -r line; do
        DOWNLOADED_FILES+=("${line#Downloaded: }")
    done < <(grep "^Downloaded: " <<< "${PYTHON_OUTPUT}")

    if [[ ${#DOWNLOADED_FILES[@]} -gt 0 ]]; then
        git add -f -- "${DOWNLOADED_FILES[@]}"
        git diff --cached --quiet || git commit -m "[skip ci] Downloaded Jira attachments for ${JIRA_TICKET}"
    fi
fi
