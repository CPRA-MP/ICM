from cpra.mp.data import write_data
from cpra.mp.data.grids import GRIDS
from cpra.mp.data.variables import VARIABLES

import argparse
from datetime import date
import os
import pandas as pd
import numpy as np

script_name = os.path.basename(__file__)

#api var name: hydro file name
hydro_var_lookup = {
    "flom": "FLOm.out",
    "sal": "SAL.out",
    "sedacc": "SedAcc.out",
    "sedacc_marshedge": "SedAcc_MarshEdge.out",
    "sedacc_marshint": "SedAcc_MarshInt.out",
    "stg": "STG.out",
    "tmp": "TMP.out",
    "trg": "TRG.out",
    "tss": "TSS.out",
    "stgm": "STGm.out"
    }

aggregate_type='mean'

#only read what you need to minimize memory requirement
def read_single_year(csv_path, start_year, target_year, expected_compartments=None):

    if target_year < start_year:
        raise ValueError("target_year must be greater than or equal to start_year")

    model_start_date = date(start_year, 1, 1)
    target_start_date = date(target_year, 1, 1)
    target_end_date = date(target_year + 1, 1, 1)

    #number of daily rows before the requested year.
    rows_to_skip = (target_start_date - model_start_date).days

    #number of rows in the requested year, 365 or 366.
    rows_to_read = (target_end_date - target_start_date).days

    df = pd.read_csv(
        csv_path,
        header=None,
        names=None,
        skiprows=rows_to_skip,
        nrows=rows_to_read,
    )

    if len(df) != rows_to_read:
        raise ValueError(
            f"{csv_path}: expected {rows_to_read} daily rows for {target_year}, "
            f"but read {len(df)}; refusing to write a partial year"
        )
    if expected_compartments is not None and df.shape[1] != expected_compartments:
        raise ValueError(
            f"{csv_path}: expected {expected_compartments} compartment columns, "
            f"but found {df.shape[1]}"
        )
    # Explicit string names are required by the API's wide-to-long detector.
    # Source column 1 corresponds to compartment 1, as in the original script.
    df.columns = [str(i) for i in range(1, df.shape[1] + 1)]
    df = df.apply(pd.to_numeric, errors="raise")

    df.insert(
        0,
        "calendar_day",
        pd.date_range(
        start=f"{target_year}-01-01",
        periods=rows_to_read,
        freq="D"
        )
    )

    #for verification only, not used in calculations or write_data
    date_min = df["calendar_day"].min().date()
    date_max = df["calendar_day"].max().date()

    print(f"Read CSV Output Complete\n\
          start_year: {start_year} target_year: {target_year}\n\
          rows_to_skip: {rows_to_skip} rows_to_read: {rows_to_read}\n\
          date_min: {date_min} date_max: {date_max}")

    return df

def postprocess_hydro(out_path,year,base_icm,model,grid_version,start_year,sterm,gterm):
    
    #define where to write processed data and catalog files
    base_path = f"{out_path}/data"
    catalog_path = f"{out_path}/catalog"
    
    # New output and catalog files inherit group-write permissions under normal
    # POSIX creation modes. Existing directory permissions/ACLs still apply.
    previous_umask = os.umask(0o002)
    try:

        scenario_id = int(sterm[1:])
        model_group_id = int(gterm[1:])

        for var, file in hydro_var_lookup.items():

            print(f"Begin processing {var}")

            var_properties = VARIABLES[var]
            # Use NumPy dtypes in pandas: Float32 -> float32, Float64 -> float64.
            # Pandas "Float32" is a nullable extension dtype, not NumPy float32.
            var_dtype = np.dtype(str(var_properties.dtype).lower())

            geographic_units = var_properties.geographic_units[0]
            grid_str = f'{geographic_units}{grid_version}'

            filepath = f'{base_icm}/{file}'

            #read dataframe here
            grid = GRIDS[grid_str]
            if grid.id_min != 1 or grid.id_max != grid.id_count:
                raise ValueError(f"{grid_str}: this script requires consecutive compartment IDs starting at 1")
            df = read_single_year(filepath, start_year, year, grid.id_count)

            #select columns for compartments only, use this for averaging
            numeric_cols = df.columns.drop("calendar_day")

            if 'daily' in var_properties.time_units:
                time_unit='daily'

                df_daily = df.copy() # create a copy of df, need df with pandas-type dates for later

                # after filtering we need to convert pandas date to python date for final write_data
                df_daily["calendar_day"] = df_daily["calendar_day"].dt.date

                # convert results datatype
                df_daily[numeric_cols] = df_daily[numeric_cols].astype(var_dtype)

                #write data to view in mpdp
                write_data(data=df_daily,
                            base_path=base_path,
                            catalog_path=catalog_path,
                            variable=var,
                            time_unit=time_unit,
                            grid=grid_str,
                            model=model,
                            scenario_id=scenario_id,
                            model_group_id=model_group_id,
                            aggregate_type=aggregate_type
                            )

                print(f"Daily processing for {var} complete")


            if 'monthly' in var_properties.time_units:
                time_unit='monthly'

                # calculate monthly average
                df_monthly = (
                    df
                    .groupby(df["calendar_day"].dt.to_period("M"))[numeric_cols]
                    .mean()
                    .reset_index()
                )

                df_monthly["calendar_day"] = df_monthly["calendar_day"].dt.to_timestamp().dt.date
                df_monthly[numeric_cols] = df_monthly[numeric_cols].astype(var_dtype)

                #write data to view in mpdp
                write_data(data=df_monthly,
                            base_path=base_path,
                            catalog_path=catalog_path,
                            variable=var,
                            time_unit=time_unit,
                            grid=grid_str,
                            model=model,
                            scenario_id=scenario_id,
                            model_group_id=model_group_id,
                            aggregate_type=aggregate_type
                            )

                print(f"Monthly processing for {var} complete")


            if 'annual' in var_properties.time_units:
                time_unit='annual'

                # calculate annual average
                df_annual = (
                    df
                    .groupby(df["calendar_day"].dt.to_period("Y"))[numeric_cols]
                    .mean()
                    .reset_index()
                )

                # convert calendar_day to calendar_year and assign datatype for year values
                df_annual["calendar_year"] = (
                    df_annual.pop("calendar_day")
                    .dt.year
                    .astype("int32")
                )

                df_annual[numeric_cols] = df_annual[numeric_cols].astype(var_dtype)

                #write data to view in mpdp
                write_data(data=df_annual,
                            base_path=base_path,
                            catalog_path=catalog_path,
                            variable=var,
                            time_unit='annual',
                            grid=grid_str,
                            model=model,
                            scenario_id=scenario_id,
                            model_group_id=model_group_id,
                            aggregate_type='mean'
                            )

                print(f"Annual processing for {var} complete")

    finally:
        os.umask(previous_umask)

def main():
    #Expected values to be read in from ICM_control.csv
    # base_icm = '/path/to/model/run/S##/G###/[hydro,geomorph,veg]'
    # model = 'icm_v26.0.0'
    # grid_version = '_v002'
    # start_year = 2025

    parser = argparse.ArgumentParser()
    #define output path
    parser.add_argument("--out_path", required=True)

    #yearly value from ICM.py iterations
    parser.add_argument("--year", required=True, type=int)

    #static values read from ICM_control.csv
    parser.add_argument("--base_icm", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--grid_version", required=True)
    parser.add_argument("--start_year", required=True, type=int)
    parser.add_argument("--sterm", required=True)
    parser.add_argument("--gterm", required=True)

    args = parser.parse_args()

    postprocess_hydro(
        out_path=args.out_path,
        year=args.year,
        base_icm=args.base_icm,
        model=args.model,
        grid_version=args.grid_version,
        start_year=args.start_year,
        sterm=args.sterm,
        gterm=args.gterm
        )

    print(f"{script_name} completed for year {args.year}")

if __name__ == "__main__":
    main()
