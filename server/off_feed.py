# ExpiryLens - shared home inventory with expiry dates
# Copyright (C) 2026 Leproide
# Author: https://github.com/Leproide
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Open Food Facts feed metadata. All cursors are upstream Unix seconds."""
import gzip
import json
import re
from datetime import datetime
from urllib.parse import quote
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from i18n import LocalizedError

DELTA = 'https://static.openfoodfacts.org/data/delta/'
BUCKET = 'https://openfoodfacts-ds.s3.eu-west-3.amazonaws.com/'
KEY = 'openfoodfacts-products.jsonl.gz'
NAME = re.compile(r'openfoodfacts_products_(\d+)_(\d+)\.json\.gz')


class Gap(LocalizedError):
    """The delta chain cannot be continued from the published checkpoint."""


def metadata(url):
    with urlopen(Request(url, headers={'User-Agent': 'ExpiryLens/catalog-sync'}), timeout=45) as response:
        data = response.read(1024 * 1024)
        if response.read(1):
            raise LocalizedError('off_metadata_too_large')
        return data


def index():
    spans = set()
    for name in metadata(DELTA + 'index.txt').decode('ascii').split():
        match = NAME.fullmatch(name)
        if not match:
            raise LocalizedError('off_index_format')
        start, end = map(int, match.groups())
        if start >= end or start <= 0:
            raise LocalizedError('off_span_invalid')
        spans.add((start, end))
    if not spans:
        raise LocalizedError('off_index_empty')
    return sorted(spans)


def chain(spans, cursor):
    pending = []
    for start, end in spans:
        if end <= cursor:
            continue
        if start > cursor or (pending and start != cursor):
            raise Gap('gap_range')
        pending.append((start, end))
        cursor = end
    return pending


def snapshot():
    root = ElementTree.fromstring(metadata(BUCKET + '?versions&prefix=' + KEY + '&max-keys=32'))
    versions = [{n.tag.split('}')[-1]: n.text for n in v} for v in root.findall('{*}Version')]
    versions = [v for v in versions if v['Key'] == KEY]
    if not versions or versions[0]['IsLatest'] != 'true':
        raise LocalizedError('off_snapshot_missing')
    current = versions[0]
    # Daily mongoexport and S3 upload run sequentially. A previous distinct
    # payload was already uploaded before the current export started.
    earlier = next((v for v in versions[1:] if v['ETag'] != current['ETag']), None)
    bound = int(datetime.fromisoformat(earlier['LastModified']).timestamp()) - 1 if earlier else None
    version = current['VersionId']
    if version in ('', 'null') or not int(current['Size']):
        raise LocalizedError('off_snapshot_unversioned')
    return BUCKET + KEY + '?versionId=' + quote(version, safe=''), version, bound


def records(path):
    with gzip.open(path, 'rb') as stream:
        for line in stream:
            r = json.loads(line)
            if not isinstance(r, dict):
                raise LocalizedError('off_record_format')
            yield r
