#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026 Lars Vilhuber and contributors.
# Author(s): Lars Vilhuber
# Licensed under the BSD 3-Clause License; see the LICENSE file at the repository root.

"""
JIRA Information Fetcher for AEA Data Editor

Retrieves various information fields from JIRA for a given issue.

Usage:
    python3 jira_get_info.py <issue-key> [keyword]
    python3 jira_get_info.py -h|--help

Arguments:
    issue-key    JIRA issue key (e.g., aearep-8361, AEAREP-1234), or 'auto' for the
                 latest case of the repository: $jiraticket, else the jiraticket
                 in config.yml, else AEAREP-NNNN deduced from the repository
                 name (aearep-NNNN)
    keyword      Type of information to retrieve (optional, defaults to 'doi')

Keywords:
    doi          - DOI (from RepositoryDOI or constructed from openICPSR fields)
    openicpsrurl - openICPSR alternate URL
    openicpsr    - openICPSR Project Number
    dcaf_private - Check if DCAF_Access_Restrictions_V2 contains "Yes, data can be made available privately"
                   Returns "yes" if present, empty string otherwise
    mcid         - Manuscript Central Identifier
    mctitle      - Manuscript title (extracted from Description field)
    sivacorid    - SIVACOR ID
    replicationurl - Replication package URL (from 'Replication package URL' field)
    boxfolderid  - Restricted data Box Folder ID
    reasonforfailure - Checked options on 'Reason for Failure to be Fully
                   Reproduced' (multi-checkbox), one per line
    mcstatus     - MCStatus of the case (latest case of the repository with 'auto')

Examples:
    python3 jira_get_info.py aearep-8361 doi
    python3 jira_get_info.py aearep-8361 openicpsrurl
    python3 jira_get_info.py aearep-8361 openicpsr
    python3 jira_get_info.py aearep-8361 dcaf_private
    python3 jira_get_info.py aearep-8361 mcid
    python3 jira_get_info.py aearep-8361 mctitle
    python3 jira_get_info.py aearep-8361 sivacorid
    python3 jira_get_info.py aearep-8361 replicationurl
    python3 jira_get_info.py aearep-8361 boxfolderid
    python3 jira_get_info.py aearep-8361 reasonforfailure
    python3 jira_get_info.py aearep-8361 mcstatus
    python3 jira_get_info.py auto mcstatus            # latest case of this repository
    python3 jira_get_info.py aearep-8361              # defaults to 'doi'

Environment Variables Required:
    JIRA_USERNAME - Your Jira email address
    JIRA_API_KEY  - API token from https://id.atlassian.com/manage-profile/security/api-tokens

    To obtain a JIRA API token:
    1. Visit https://id.atlassian.com/manage-profile/security/api-tokens
    2. Click "Create API token"
    3. Copy the token and set it as JIRA_API_KEY environment variable

Output:
    Prints requested information to stdout
    Prints nothing if information is not available
    Exit code 0 on success, 1 on error

Error Handling:
    - Missing credentials: Exits silently with empty output
    - Rejected credentials: Prints error to stderr, empty output
    - Invalid issue key: Exits silently with empty output
    - Unknown keyword: Prints error to stderr and exits with code 1
    - Network errors: Exits silently with empty output
"""

import os
import re
import subprocess
import sys

from jira_auth import JiraAuthError, check_issue_key, connect, normalize_issue_key
from jira_add_comment import resolve_issue_key as resolve_configured_key


def get_jira_client():
    """Initialize and return authenticated Jira client."""
    jira_username = os.environ.get('JIRA_USERNAME')
    jira_api_key = os.environ.get('JIRA_API_KEY')

    if not jira_username or not jira_api_key:
        return None

    try:
        jira, _ = connect(jira_username, jira_api_key)
        return jira
    except JiraAuthError as e:
        print(f"Error: {e}", file=sys.stderr)
        return None
    except Exception:
        return None


def build_field_map(jira):
    """Build a mapping of field names to field IDs."""
    field_map = {}
    try:
        all_fields = jira.fields()
        for field in all_fields:
            field_map[field['name']] = field['id']
    except Exception:
        pass
    return field_map


def get_field_value(issue, field_map, field_name):
    """Get the value of a field by name."""
    field_id = field_map.get(field_name)
    if not field_id:
        return None

    try:
        return getattr(issue.fields, field_id, None)
    except Exception:
        return None


def get_doi_from_jira(issue, field_map):
    """
    Get DOI from JIRA issue.

    Returns:
        DOI string if found, empty string otherwise
    """
    # Try to get RepositoryDOI first
    repo_doi = get_field_value(issue, field_map, 'RepositoryDOI')

    if repo_doi and str(repo_doi).strip():
        return str(repo_doi).strip()

    # Fall back to constructing from openICPSR fields
    icpsr_number = get_field_value(issue, field_map, 'openICPSR Project Number')
    icpsr_version = get_field_value(issue, field_map, 'openICPSRversion')

    if icpsr_number and str(icpsr_number).strip():
        icpsr_num_str = str(icpsr_number).strip()
        icpsr_ver_str = str(icpsr_version).strip() if icpsr_version and str(icpsr_version).strip() else 'V1'
        return f'https://doi.org/10.3886/E{icpsr_num_str}{icpsr_ver_str}'

    return ""


def get_openicpsr_url_from_jira(issue, field_map):
    """
    Get openICPSR alternate URL from JIRA issue.

    Returns:
        openICPSR URL if found, empty string otherwise
    """
    url = get_field_value(issue, field_map, 'openICPSR alternate URL')

    if url and str(url).strip():
        return str(url).strip()

    return ""


def check_dcaf_private_data(issue, field_map):
    """
    Check if DCAF_Access_Restrictions_V2 contains "Yes, data can be made available privately".

    Returns:
        "yes" if the field contains the target text, empty string otherwise
    """
    dcaf_value = get_field_value(issue, field_map, 'DCAF_Access_Restrictions_V2')

    if dcaf_value:
        # Handle both string and list cases
        if isinstance(dcaf_value, list):
            # Check if any item in the list matches
            for item in dcaf_value:
                if "Yes, data can be made available privately" in str(item):
                    return "yes"
        elif "Yes, data can be made available privately" in str(dcaf_value):
            return "yes"

    return ""


def get_manuscript_central_id(issue, field_map):
    """
    Get Manuscript Central Identifier from JIRA issue.

    Returns:
        Manuscript Central Identifier if found, empty string otherwise
    """
    mcid = get_field_value(issue, field_map, 'Manuscript Central identifier')

    if mcid and str(mcid).strip():
        return str(mcid).strip()

    return ""


def get_manuscript_title(issue, field_map):
    """
    Get Manuscript title from JIRA issue Description field.
    Parses the description for text in quotes following "entitled".

    Returns:
        Manuscript title if found, empty string otherwise
    """
    import re

    # Get the description field
    description = issue.fields.description if hasattr(issue.fields, 'description') else None

    if not description:
        return ""

    # Look for pattern like 'entitled "Title Text"' in the first few lines
    lines = description.split('\n')[:10]  # Check first 10 lines

    for line in lines:
        # Match pattern: entitled "title" or entitled 'title'
        match = re.search(r'entitled\s+["\']([^"\']+)["\']', line, re.IGNORECASE)
        if match:
            # Remove trailing comma if present
            title = match.group(1).strip()
            return title.rstrip(',')

    return ""


def get_sivacor_id(issue, field_map):
    """
    Get SIVACOR ID from JIRA issue.

    Returns:
        SIVACOR ID if found, empty string otherwise
    """
    sivacor_id = get_field_value(issue, field_map, 'SIVACOR ID')

    if sivacor_id and str(sivacor_id).strip():
        return str(sivacor_id).strip()

    return ""


def get_replication_package_url(issue, field_map):
    """
    Get Replication package URL from JIRA issue.

    Returns:
        Replication package URL if found, empty string otherwise
    """
    url = get_field_value(issue, field_map, 'Replication package URL')

    if url and str(url).strip():
        return str(url).strip()

    return ""


def get_openicpsr_project_number(issue, field_map):
    """
    Get openICPSR Project Number from JIRA issue.

    Returns:
        openICPSR Project Number if found, empty string otherwise
    """
    project_number = get_field_value(issue, field_map, 'openICPSR Project Number')

    if project_number and str(project_number).strip():
        return str(project_number).strip()

    return ""


def get_box_folder_id(issue, field_map):
    """
    Get Restricted data Box Folder ID from JIRA issue.

    Returns:
        Box folder ID if found, empty string otherwise
    """
    box_folder_id = get_field_value(issue, field_map, 'Restricted data Box Folder ID')

    if box_folder_id and str(box_folder_id).strip():
        return str(box_folder_id).strip()

    return ""


def get_reason_for_failure(issue, field_map):
    """
    Get the currently checked 'Reason for Failure to be Fully Reproduced'
    options from JIRA (a multi-checkbox custom field).

    Returns:
        Newline-separated list of checked option values, empty string if none set
    """
    value = get_field_value(issue, field_map, 'Reason for Failure to be Fully Reproduced')

    if not value:
        return ""

    if isinstance(value, list):
        options = [str(getattr(item, 'value', item)).strip() for item in value]
        options = [o for o in options if o]
        return "\n".join(options)

    return str(value).strip()


def get_mcstatus(issue, field_map):
    """
    Get MCStatus from JIRA issue.

    Returns:
        MCStatus if found, empty string otherwise
    """
    value = get_field_value(issue, field_map, 'MCStatus')

    if value is None:
        return ""

    # Select-list fields come back as objects carrying the choice in .value
    return str(getattr(value, 'value', value)).strip()


def repository_name():
    """Name of the repository: Bitbucket's slug, else the git top-level directory."""
    slug = os.environ.get('BITBUCKET_REPO_SLUG', '').strip()
    if slug:
        return slug
    try:
        top = subprocess.run(['git', 'rev-parse', '--show-toplevel'], capture_output=True,
                             text=True, check=True).stdout.strip()
    except Exception:
        return ""
    return os.path.basename(top)


def resolve_latest_case(issue_key):
    """
    Resolve the issue key of the latest case of the repository.

    An explicit key is normalized to a full key (a bare number would be read by
    Jira as an internal issue ID). 'auto' resolves from $jiraticket, then
    from config.yml, then from the repository number (aearep-NNNN -> AEAREP-NNNN).
    Returns '' when nothing can be resolved.
    """
    if issue_key.strip().lower() != 'auto':
        return normalize_issue_key(issue_key)

    key = resolve_configured_key('auto')
    if key:
        return normalize_issue_key(key)

    match = re.match(r'^aearep-(\d+)', repository_name(), re.IGNORECASE)
    if match:
        return f'AEAREP-{match.group(1)}'
    return ""


def get_info_from_jira(issue_key, keyword='doi'):
    """
    Get information from JIRA issue based on keyword.

    Args:
        issue_key: JIRA issue key (e.g., 'AEAREP-8361')
        keyword: Type of information to retrieve ('doi' or 'openicpsrurl')

    Returns:
        Requested information if found, empty string otherwise
    """
    issue_key = resolve_latest_case(issue_key)
    if not issue_key:
        return ""

    # Get JIRA client
    jira = get_jira_client()
    if not jira:
        return ""

    try:
        # Get issue
        issue = check_issue_key(jira.issue(issue_key), issue_key)

        # Build field map
        field_map = build_field_map(jira)

        # Route to appropriate function based on keyword
        keyword_lower = keyword.lower()
        if keyword_lower == 'doi':
            return get_doi_from_jira(issue, field_map)
        elif keyword_lower == 'openicpsrurl':
            return get_openicpsr_url_from_jira(issue, field_map)
        elif keyword_lower == 'openicpsr':
            return get_openicpsr_project_number(issue, field_map)
        elif keyword_lower == 'dcaf_private':
            return check_dcaf_private_data(issue, field_map)
        elif keyword_lower == 'mcid':
            return get_manuscript_central_id(issue, field_map)
        elif keyword_lower == 'mctitle':
            return get_manuscript_title(issue, field_map)
        elif keyword_lower == 'sivacorid':
            return get_sivacor_id(issue, field_map)
        elif keyword_lower == 'replicationurl':
            return get_replication_package_url(issue, field_map)
        elif keyword_lower == 'boxfolderid':
            return get_box_folder_id(issue, field_map)
        elif keyword_lower == 'reasonforfailure':
            return get_reason_for_failure(issue, field_map)
        elif keyword_lower == 'mcstatus':
            return get_mcstatus(issue, field_map)
        else:
            print(f"Unknown keyword: {keyword}", file=sys.stderr)
            return ""

    except Exception:
        return ""


def print_help():
    """Print help message with available keywords."""
    help_text = """
JIRA Information Fetcher for AEA Data Editor

Usage:
    python3 jira_get_info.py <issue-key> [keyword]
    python3 jira_get_info.py -h|--help

Arguments:
    issue-key    JIRA issue key (e.g., aearep-8361, AEAREP-1234), or 'auto' for the
                 latest case of the repository: $jiraticket, else the jiraticket
                 in config.yml, else AEAREP-NNNN deduced from the repository
                 name (aearep-NNNN)
    keyword      Type of information to retrieve (optional, defaults to 'doi')

Available Keywords:
    doi          - DOI (from RepositoryDOI or constructed from openICPSR fields)
    openicpsrurl - openICPSR alternate URL
    openicpsr    - openICPSR Project Number
    dcaf_private - Check if DCAF_Access_Restrictions_V2 contains "Yes, data can be made available privately"
                   Returns "yes" if present, empty string otherwise
    mcid         - Manuscript Central Identifier
    mctitle      - Manuscript title (extracted from Description field)
    sivacorid    - SIVACOR ID
    replicationurl - Replication package URL (from 'Replication package URL' field)
    boxfolderid  - Restricted data Box Folder ID
    reasonforfailure - Checked options on 'Reason for Failure to be Fully
                   Reproduced' (multi-checkbox), one per line
    mcstatus     - MCStatus of the case (latest case of the repository with 'auto')

Examples:
    python3 jira_get_info.py aearep-8361 doi
    python3 jira_get_info.py aearep-8361 openicpsrurl
    python3 jira_get_info.py aearep-8361 openicpsr
    python3 jira_get_info.py aearep-8361 dcaf_private
    python3 jira_get_info.py aearep-8361 mcid
    python3 jira_get_info.py aearep-8361 mctitle
    python3 jira_get_info.py aearep-8361 sivacorid
    python3 jira_get_info.py aearep-8361 replicationurl
    python3 jira_get_info.py aearep-8361 boxfolderid
    python3 jira_get_info.py aearep-8361 reasonforfailure
    python3 jira_get_info.py aearep-8361 mcstatus
    python3 jira_get_info.py auto mcstatus            # latest case of this repository
    python3 jira_get_info.py aearep-8361              # defaults to 'doi'

Environment Variables Required:
    JIRA_USERNAME - Your Jira email address
    JIRA_API_KEY  - API token from https://id.atlassian.com/manage-profile/security/api-tokens

    To obtain a JIRA API token:
    1. Visit https://id.atlassian.com/manage-profile/security/api-tokens
    2. Click "Create API token"
    3. Copy the token and set it as JIRA_API_KEY environment variable
"""
    print(help_text)


def main():
    # Handle help flag
    if len(sys.argv) > 1 and sys.argv[1] in ['-h', '--help']:
        print_help()
        sys.exit(0)

    if len(sys.argv) < 2:
        print("Usage: jira_get_info.py <issue-key> [keyword]", file=sys.stderr)
        print("       jira_get_info.py -h|--help", file=sys.stderr)
        print("", file=sys.stderr)
        print("Available keywords: doi, openicpsrurl, openicpsr, dcaf_private, mcid, mctitle, sivacorid, replicationurl, boxfolderid, reasonforfailure, mcstatus", file=sys.stderr)
        sys.exit(1)

    issue_key = sys.argv[1]
    keyword = sys.argv[2] if len(sys.argv) > 2 else 'doi'

    info = get_info_from_jira(issue_key, keyword)

    if info:
        print(info)


if __name__ == '__main__':
    main()
