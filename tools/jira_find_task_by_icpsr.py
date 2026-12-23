#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026 Lars Vilhuber and contributors.
# Author(s): Lars Vilhuber
# Licensed under the BSD 3-Clause License; see the LICENSE file at the repository root.

"""
Find the highest-numbered Jira issue (any issue type except sub-tasks) for a
given openICPSR project ID.

Usage:
    python3 jira_find_task_by_icpsr.py <openICPSR-ID>

Arguments:
    openICPSR-ID    openICPSR project number (e.g., 123456)

Output:
    Prints the highest-numbered matching issue key to stdout (e.g., AEAREP-8885)
    Prints nothing if not found or credentials missing
    Exit code 0 on success, 1 on usage error

Note:
    Deliberately does not filter by issue type. A revision reuses the same
    openICPSR project number but gets a new Jira issue that is not necessarily
    a "Task" (e.g. "Urgent Request"), so filtering by issue type can miss it.

    Sub-tasks are excluded, though. Jira creates the "Prepare Part A" and
    "Prepare Part B" sub-tasks with the parent's openICPSR project number,
    and their keys are higher than the parent's, so without the exclusion the
    lookup returns a sub-task, which carries no attachments (e.g. AEAREP-10727
    instead of its parent AEAREP-10717).

Environment Variables Required:
    JIRA_USERNAME - Your Jira email address
    JIRA_API_KEY  - API token from https://id.atlassian.com/manage-profile/security/api-tokens
"""

import os
import sys

from jira_auth import connect


def get_jira_client():
    """Initialize and return authenticated Jira client, or None.

    Silent on every failure, rejected credentials included: callers capture
    this script's stderr together with stdout as the issue key.
    """
    jira_username = os.environ.get('JIRA_USERNAME')
    jira_api_key = os.environ.get('JIRA_API_KEY')

    if not jira_username or not jira_api_key:
        return None

    try:
        jira, _ = connect(jira_username, jira_api_key)
        return jira
    except Exception:
        return None


def find_task_by_icpsr(openicpsr_id):
    """
    Find the highest-numbered Jira issue for the given openICPSR project ID,
    regardless of issue type, but never a sub-task.

    Returns:
        Issue key string (e.g., 'AEAREP-8885'), or empty string if not found.
    """
    jira = get_jira_client()
    if not jira:
        return ""

    try:
        all_fields = jira.fields()
        field_map = {f['name']: f['id'] for f in all_fields}
        field_id = field_map.get('openICPSR Project Number')

        if field_id:
            # Use cf[XXXXX] syntax for reliable custom field JQL queries
            cf_number = field_id.replace('customfield_', '')
            field_clause = f'cf[{cf_number}] = "{openicpsr_id}"'
        else:
            # Fallback: use display name in quotes
            field_clause = f'"openICPSR Project Number" = "{openicpsr_id}"'
        # Sub-tasks inherit the parent's openICPSR number (see the module note)
        jql = (
            f'project = AEAREP '
            f'AND {field_clause} '
            f'AND issuetype not in subTaskIssueTypes() '
            f'ORDER BY key DESC'
        )

        issues = jira.search_issues(jql, maxResults=1)
        if issues:
            return issues[0].key
    except Exception:
        pass

    return ""


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ['-h', '--help']:
        print("Usage: jira_find_task_by_icpsr.py <openICPSR-ID>", file=sys.stderr)
        print("Environment: JIRA_USERNAME, JIRA_API_KEY", file=sys.stderr)
        sys.exit(1 if len(sys.argv) < 2 else 0)

    openicpsr_id = sys.argv[1].strip()
    result = find_task_by_icpsr(openicpsr_id)
    if result:
        print(result)


if __name__ == '__main__':
    main()
