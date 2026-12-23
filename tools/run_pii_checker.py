#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026 Lars Vilhuber and contributors.
# Author(s): Lars Vilhuber
# Licensed under the BSD 3-Clause License; see the LICENSE file at the repository root.

"""
Run pii-checker (https://github.com/AEADataEditor/pii-checker) on a deposit
and sort its results into what may be committed and what may not.

pii-checker writes two workbooks into the package directory (with
--strip-details):
  pii_checker_results.xlsx            includes the values shown to the model
  pii_checker_results-nodetails.xlsx  the same without those values
The first is moved to --full-dir (an artifact of the pipeline run, never committed), the
second to --output-dir. A one-paragraph summary of the counts goes to
--summary-file, for the Jira comment.

The model is served by an LLM server with an OpenAI-compatible API (GET
/v1/models, POST /v1/chat/completions), such as llama.cpp's llama-server.
pii-checker talks to it with its "openai" provider. The server is reached at
--endpoint, else $LLM_ENDPOINT, else $OLLAMA_ENDPOINTS (the older name, still
accepted), else port 11434 of the default gateway: in a container started by
a Bitbucket Docker runner, the gateway is the host that also serves the
model. These give the server's root URL; /v1 is added to it.

Before pii-checker starts, the script checks that the server lists the model
(else it stops and names the models it does list), and sends it a tiny
request, so that a server that loads models on demand (llama.cpp's router
does, in 30 to 60 seconds) has the model loaded before the real work starts.

A model running largely on the CPU still works, but runs for hours. So a
short fixed prompt then measures the generation speed. Below
--min-tokens-per-sec, the script measures again every --retry-minutes, until
the model is fast enough or --wait-minutes have passed; then it gives up
(exit 3) with a message saying why, which also goes to --summary-file for the
Jira comment. (The OpenAI API has no way to unload or reload a model, so the
script can only wait for whatever slows it down to go away.)

--think (the PiiThink pipeline variable) says whether the model "thinks"
(reasons before answering): false by default. In a small test (one package, 21
columns), thinking made runs 3 to 4 times slower and changed no direct-PII
flag, though some borderline flags differed; off is also how the earlier
Ollama-based runs worked. It goes to
pii-checker as LLM_THINK, which sends it as chat_template_kwargs.enable_thinking
(llama.cpp honours it), and the script's own requests use the same setting, so
the speed is measured the way pii-checker will run. The speed counts every
generated token, including those of the thinking.

Usage:
    python3 tools/run_pii_checker.py DIRECTORY --checker-dir PATH [--model NAME]
        [--endpoint URL] [--full-dir DIR] [--output-dir DIR] [--summary-file FILE]
        [--min-tokens-per-sec N] [--wait-minutes N] [--retry-minutes N] [--think false|true]

Run it with a Python that has pii-checker's requirements and the openai
package installed (it runs pii-checker with the same interpreter);
automations/34_run_pii_checker.sh sets that up.
"""

import argparse
import datetime
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import time
import urllib.parse
import urllib.request

RESULTS = 'pii_checker_results.xlsx'
NODETAILS = 'pii_checker_results-nodetails.xlsx'
DEFAULT_PORT = 11434
DEFAULT_MODEL = 'gemma4-26b'
WARMUP_TIMEOUT = 900  # seconds; a 25B model loads from a cold disk in a few minutes
BENCH_TIMEOUT = 600  # seconds; 128 tokens, even on the CPU
BENCH_PROMPT = 'List the first twenty prime numbers, separated by commas.'
BENCH_TOKENS = 128
SLOW = 3  # exit status when the model stays too slow
MIN_RATE = 40.0  # tokens/s; gemma4:26b made about 100 under Ollama on two RTX 3060s
# pii-checker's openai provider refuses an empty key; local servers ignore it
PLACEHOLDER_KEY = 'not-needed'

# Overview sheet labels of pii-checker's results workbook
COUNTS = [
    ('Columns checked', 'columns checked'),
    ('Flagged: direct PII', 'direct PII'),
    ('Flagged: possible indirect PII', 'possible indirect PII'),
    ('Flagged: internal ID', 'internal IDs'),
]


def default_gateway(route_file='/proc/net/route'):
    """IPv4 address of the default gateway, or None."""
    try:
        with open(route_file) as f:
            next(f)  # header
            for line in f:
                fields = line.split()
                if len(fields) > 2 and fields[1] == '00000000':
                    return socket.inet_ntoa(struct.pack('<L', int(fields[2], 16)))
    except (OSError, ValueError, StopIteration):
        pass
    return None


def resolve_endpoint(endpoint=None, environ=os.environ, route_file='/proc/net/route'):
    """Root URL of the LLM server (without /v1)."""
    if endpoint:
        return endpoint
    for name in ('LLM_ENDPOINT', 'OLLAMA_ENDPOINTS'):
        if environ.get(name):
            return environ[name].split(',')[0].strip()
    gateway = default_gateway(route_file)
    return f"http://{gateway or 'localhost'}:{DEFAULT_PORT}"


def base_url(endpoint):
    """OpenAI base URL of the server: the endpoint with /v1 (once)."""
    endpoint = endpoint.rstrip('/')
    if endpoint.endswith('/v1'):
        endpoint = endpoint[:-3]
    return endpoint + '/v1'


def api(base, path, payload=None, timeout=60):
    """JSON response of an OpenAI-API call (POST if there is a payload)."""
    request = urllib.request.Request(
        base + path,
        data=None if payload is None else json.dumps(payload).encode(),
        headers={'Content-Type': 'application/json',
                 'Authorization': 'Bearer ' + (os.environ.get('OPENAI_API_KEY') or PLACEHOLDER_KEY)})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read() or b'{}')


def list_models(base):
    """Ids of the models the server offers."""
    return [m['id'] for m in api(base, '/models').get('data', []) if m.get('id')]


def chat(base, model, prompt, max_tokens, timeout, think=False):
    return api(base, '/chat/completions',
               {'model': model, 'messages': [{'role': 'user', 'content': prompt}],
                'max_tokens': max_tokens, 'temperature': 0, 'stream': False,
                'chat_template_kwargs': {'enable_thinking': think}}, timeout)


def warm_up(base, model, timeout=WARMUP_TIMEOUT, think=False):
    """A tiny request, which makes a server that loads models on demand load it."""
    chat(base, model, 'Reply with OK.', 8, timeout, think)


def measure_speed(base, model, timeout=BENCH_TIMEOUT, clock=time.monotonic, think=False):
    """Tokens per second generated for a short fixed prompt: llama.cpp's own
    figure (timings.predicted_per_second) if the server gives one, else the
    completion tokens divided by the time the request took. Both count the
    tokens of the model's thinking too."""
    start = clock()
    result = chat(base, model, BENCH_PROMPT, BENCH_TOKENS, timeout, think)
    elapsed = clock() - start
    rate = (result.get('timings') or {}).get('predicted_per_second')
    if rate:
        return float(rate)
    count = (result.get('usage') or {}).get('completion_tokens', 0)
    return count / elapsed if count and elapsed > 0 else 0.0


def wait_for_speed(base, model, min_rate, wait_minutes, retry_minutes,
                   clock=time.monotonic, sleep=time.sleep, log=None, think=False):
    """Measures the speed of the model; while it is below min_rate, waits
    retry_minutes and measures again, for up to wait_minutes. Returns
    (ok, message)."""
    log = log or (lambda text: print(f"run_pii_checker: {text}", file=sys.stderr))
    deadline = clock() + wait_minutes * 60
    best = 0.0
    while True:
        rate = measure_speed(base, model, think=think)
        best = max(best, rate)
        if rate >= min_rate:
            return True, f"{model} generates {rate:.1f} tokens/s (minimum {min_rate:g})"
        if clock() + retry_minutes * 60 > deadline:
            return False, (
                f"pii-checker did not run: {model} generated at most {best:.1f} tokens/s, "
                f"below the minimum of {min_rate:g} (PiiMinTokensPerSec), for {wait_minutes:g} minutes "
                f"(PiiWaitMinutes). The LLM server most likely runs the model largely on the CPU, "
                f"or the GPU is busy with other work. "
                f"Run the pipeline again once the GPU is free, or choose a smaller PiiModel.")
        log(f"{model} generates {rate:.1f} tokens/s, below {min_rate:g}; "
            f"measuring again in {retry_minutes:g} minutes")
        sleep(retry_minutes * 60)


def read_overview(path):
    """{Metric: Value} from the Overview sheet of a results workbook."""
    from openpyxl import load_workbook
    workbook = load_workbook(path, read_only=True)
    try:
        if 'Overview' not in workbook.sheetnames:
            return {}
        rows = workbook['Overview'].iter_rows(min_row=2, values_only=True)
        return {row[0]: row[1] for row in rows if row and row[0] is not None}
    finally:
        workbook.close()


ARTIFACT_DAYS = 14  # how long Bitbucket keeps the artifacts of a pipeline run


def pipeline_run(environ=os.environ):
    """Jira link to this pipeline run's step page, whose Artifacts tab offers
    the full results (Bitbucket has no link to the tab itself), or plain text
    outside Bitbucket Pipelines."""
    number = environ.get('BITBUCKET_BUILD_NUMBER')
    origin = environ.get('BITBUCKET_GIT_HTTP_ORIGIN')
    if not origin and environ.get('BITBUCKET_WORKSPACE') and environ.get('BITBUCKET_REPO_SLUG'):
        origin = f"https://bitbucket.org/{environ['BITBUCKET_WORKSPACE']}/{environ['BITBUCKET_REPO_SLUG']}"
    if not number:
        return 'the pipeline run'
    if not origin:
        return f'pipeline run #{number}'
    url = f"{origin.rstrip('/')}/pipelines/results/{number}"
    if environ.get('BITBUCKET_STEP_UUID'):
        url += '/steps/' + urllib.parse.quote(environ['BITBUCKET_STEP_UUID'], safe='')
    return f'pipeline run [#{number}|{url}]'


def summarize(overview, model, nodetails_path, full_path, environ=os.environ, today=None):
    counts = ', '.join(f"{overview.get(label, '?')} {text}" for label, text in COUNTS)
    until = (today or datetime.date.today()) + datetime.timedelta(days=ARTIFACT_DAYS)
    return (f"pii-checker (model {model}): {counts}. "
            f"Results without the values observed in the data: {{{{{nodetails_path}}}}}. "
            f"The full results, with the values shown to the model, are not committed: "
            f"download {{{{{full_path}}}}} from the Artifacts tab of {pipeline_run(environ)} "
            f"until {until:%B %-d, %Y}.")


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('directory', help='deposit directory to check')
    parser.add_argument('--checker-dir', required=True, help='pii-checker checkout')
    parser.add_argument('--model', default=DEFAULT_MODEL,
                        help='model id, as the server lists it under /v1/models (default: %(default)s)')
    parser.add_argument('--endpoint',
                        help='root URL of the OpenAI-compatible LLM server, /v1 is added '
                             '(default: $LLM_ENDPOINT, else $OLLAMA_ENDPOINTS, else port '
                             f'{DEFAULT_PORT} of the default gateway)')
    parser.add_argument('--full-dir', default='pii-checker-full',
                        help='where the full results go; must not be committed (default: %(default)s)')
    parser.add_argument('--output-dir', default='generated',
                        help='where the results without values go (default: %(default)s)')
    parser.add_argument('--summary-file',
                        help='write the summary (or why the check did not run) here as well as to stdout')
    parser.add_argument('--min-tokens-per-sec', type=float, default=MIN_RATE,
                        help='slowest acceptable generation speed; 0 skips the check (default: %(default)s)')
    parser.add_argument('--wait-minutes', type=float, default=30,
                        help='how long to keep trying for that speed (default: %(default)s)')
    parser.add_argument('--retry-minutes', type=float, default=5,
                        help='pause between attempts (default: %(default)s)')
    parser.add_argument('--think', choices=('false', 'true'), default='false',
                        help='let the model think before answering; slower (default: %(default)s)')
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if not os.path.isdir(args.directory):
        print(f"run_pii_checker: not a directory: {args.directory}", file=sys.stderr)
        return 2

    base = base_url(resolve_endpoint(args.endpoint))
    think = args.think == 'true'
    try:
        models = list_models(base)
    except (OSError, ValueError) as e:
        print(f"run_pii_checker: could not list the models on {base}: {e}", file=sys.stderr)
        return 1
    if args.model not in models:
        message = (f"pii-checker did not run: the LLM server at {base} does not offer the model "
                   f"{args.model} (PiiModel). It offers: {', '.join(models) or 'no models'}.")
        print(f"run_pii_checker: {message}", file=sys.stderr)
        write_summary(args.summary_file, message)
        return 1
    print(f"run_pii_checker: loading {args.model} on {base}", file=sys.stderr)
    try:
        warm_up(base, args.model, think=think)
    except (OSError, ValueError) as e:
        print(f"run_pii_checker: could not load {args.model} on {base}: {e}", file=sys.stderr)
        return 1
    if args.min_tokens_per_sec > 0:
        try:
            ok, message = wait_for_speed(base, args.model, args.min_tokens_per_sec,
                                         args.wait_minutes, args.retry_minutes, think=think)
        except (OSError, ValueError) as e:
            print(f"run_pii_checker: could not measure the speed of {args.model}: {e}", file=sys.stderr)
            return 1
        print(f"run_pii_checker: {message}", file=sys.stderr)
        if not ok:
            write_summary(args.summary_file, message)
            return SLOW

    env = dict(os.environ, LLM_PROVIDER='openai', LLM_MODEL=args.model, OPENAI_BASE_URL=base, LLM_THINK=args.think,
               OPENAI_API_KEY=os.environ.get('OPENAI_API_KEY') or PLACEHOLDER_KEY)
    run = subprocess.run(
        [sys.executable, os.path.join(args.checker_dir, 'interface.py'),
         os.path.abspath(args.directory), '--strip-details', '--model', args.model],
        cwd=args.checker_dir, env=env)
    if run.returncode != 0:
        print(f"run_pii_checker: pii-checker exited with {run.returncode}", file=sys.stderr)
        return run.returncode

    # pii-checker logs a failed package and exits 0: the workbooks tell
    produced = {name: os.path.join(args.directory, name) for name in (RESULTS, NODETAILS)}
    missing = [name for name, path in produced.items() if not os.path.isfile(path)]
    if missing:
        print(f"run_pii_checker: pii-checker did not write {', '.join(missing)}", file=sys.stderr)
        return 1

    os.makedirs(args.full_dir, exist_ok=True)
    os.makedirs(args.output_dir, exist_ok=True)
    full_path = os.path.join(args.full_dir, RESULTS)
    nodetails_path = os.path.join(args.output_dir, NODETAILS)
    shutil.move(produced[RESULTS], full_path)
    shutil.move(produced[NODETAILS], nodetails_path)

    model_label = f"{args.model}, thinking {'on' if think else 'off'}"
    summary = summarize(read_overview(nodetails_path), model_label, nodetails_path, full_path)
    print(summary)
    write_summary(args.summary_file, summary)
    return 0


def write_summary(path, text):
    if path:
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        with open(path, 'w') as f:
            f.write(text + '\n')



if __name__ == '__main__':
    sys.exit(main())
