"""
ue_import_data_tables.py - Unreal Editor Python (PIE off).

    py "D:/AI-Game-Studio-UE/WaterBalloonUE2_Football/Scripts/ue_import_data_tables.py"

Loads the studio's generated CSVs from <Project>/Data/ into DataTables under
/Game/WaterBalloon/Football/Data, creating each table on first run:

| CSV | DataTable | Row struct (create once in the editor) |
|---|---|---|
| FB_ClipEvents.csv | DT_FB_ClipEvents | S_FB_ClipEvent: Clip (Name), Event (Name), Frame (Integer), Time (Float), Length (Float), Mirror (Boolean) |
| FB_PassTable.csv | DT_FB_PassTable | S_FB_PassRow: DistanceM (Float), GroundKmh (Float), GroundTimeS (Float), LoftKmh (Float), LoftTimeS (Float), LoftApexM (Float) |

Gameplay then reads, e.g., GetDataTableRow(DT_FB_ClipEvents, "A_FB_Shoot_R.contact").Time
instead of a typed-in 0.333, and picks pass speed from DT_FB_PassTable by distance.
Python cannot create user structs, so a missing struct is reported and skipped.
"""

import os

import unreal

FOLDER = "/Game/WaterBalloon/Football/Data"
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Data")
TABLES = [  # (csv file, table asset, struct asset)
    ("FB_ClipEvents.csv", "DT_FB_ClipEvents", "S_FB_ClipEvent"),
    ("FB_PassTable.csv", "DT_FB_PassTable", "S_FB_PassRow"),
]


def log(msg):
    unreal.log("[DataTables] " + msg)


def import_table(csv_name, table_name, struct_name):
    csv_path = os.path.join(DATA_DIR, csv_name)
    if not os.path.exists(csv_path):
        return "missing " + csv_path
    struct = unreal.load_asset("%s/%s.%s" % (FOLDER, struct_name, struct_name))
    if struct is None:
        return "create struct %s/%s first (see this file's header)" % (FOLDER, struct_name)
    table = unreal.load_asset("%s/%s" % (FOLDER, table_name))
    if table is None:
        factory = unreal.DataTableFactory()
        factory.set_editor_property("struct", struct)
        table = unreal.AssetToolsHelpers.get_asset_tools().create_asset(table_name, FOLDER, unreal.DataTable, factory)
    if not unreal.DataTableFunctionLibrary.fill_data_table_from_csv_file(table, csv_path):
        return "CSV import failed (struct member names must match the CSV header)"
    unreal.EditorAssetLibrary.save_loaded_asset(table)
    rows = unreal.DataTableFunctionLibrary.get_data_table_row_names(table)
    return "ok, %d rows" % len(rows)


def main():
    for csv_name, table_name, struct_name in TABLES:
        log("%s <- %s: %s" % (table_name, csv_name, import_table(csv_name, table_name, struct_name)))


main()
