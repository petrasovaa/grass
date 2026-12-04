# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of the database drivers through the DBMI protocol

The tests exercise the driver executables through the same pipe protocol
tools use, so they catch problems in how the drivers are started and
talk to the client, not only in the SQL they implement.
"""

import os

import pytest

import grass.script as gs
from grass.tools import Tools

DATABASES = {
    "sqlite": "$GISDBASE/$LOCATION_NAME/$MAPSET/sqlite/sqlite.db",
    "dbf": "$GISDBASE/$LOCATION_NAME/$MAPSET/dbf/",
}

# Bytes which a text-mode pipe on Windows alters: line feed and carriage
# return are translated and 0x1A ends the stream. They appear in the
# protocol as the number of columns and as integer values.
SPECIAL_VALUES = [10, 13, 26]


@pytest.fixture(params=DATABASES)
def tools(request, tmp_path):
    """Tools in a session which uses the given driver for attributes"""
    project = tmp_path / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.db_connect(driver=request.param, database=DATABASES[request.param])
        yield tools


@pytest.mark.parametrize("ncols", SPECIAL_VALUES)
def test_wide_table_round_trip(tools, ncols):
    """A table with special byte values and several rows survives a round trip

    The number of columns and the inserted values are bytes which text-mode
    pipes alter. The rows are inserted one by one because the DBF driver
    rewrites its file on every change.
    """
    columns = [f"c{i}" for i in range(ncols)]
    tools.db_execute(
        sql=f"CREATE TABLE wide ({', '.join(f'{c} integer' for c in columns)})"
    )
    rows = [[value + i for i in range(ncols)] for value in SPECIAL_VALUES]
    for row in rows:
        tools.db_execute(
            sql=f"INSERT INTO wide ({', '.join(columns)})"
            f" VALUES ({', '.join(str(v) for v in row)})"
        )

    described = tools.db_describe(table="wide", flags="c", format="json").json
    assert [column["name"] for column in described["columns"]] == columns
    assert described["nrows"] == len(rows)

    selected = tools.db_select(sql="SELECT * FROM wide", format="json").json
    assert [list(record.values()) for record in selected["records"]] == rows
