from cpra.mp.data import write_data, read_fortran_array
from cpra.mp.data.variables import VARIABLES

import argparse
import os
import numpy as np

script_name = os.path.basename(__file__)

#api var name: morph file name
morph_var_lookup = {
    # "inun": "inun",             #| Inundation Depth | inun | icm | morph | Float32 | morph_pixel | annual | m | .2f | inun |  | 1 |
    "elev": "dem",              #| Topobathymetric Elevation | elev | icm | morph | Float32 | morph_pixel | annual | NAVD88 m | .2f | elev |  | 1 |
    "lnd_type": "lndtyp"        #| Land Type | lnd_type | icm | morph | Int32 | morph_pixel | annual |  | d | lnd_type |  | 1 |
    }
vars_to_process = ['elev', 'lnd_type'] #['inun', 'elev', 'lnd_type']
validate=True

def postprocess_morph(out_path,year,base_icm,model,grid_version,start_year,sterm,gterm):
    
    #define where to write processed data and catalog files
    base_path = f"{out_path}/data"
    catalog_path = f"{out_path}/catalog"
    
    for var in vars_to_process:
        file_var = morph_var_lookup.get(var)

        print(f"Begin processing {var}")
        
        var_properties = VARIABLES[var]
        var_time_unit = var_properties.time_units[0]
        geographic_units = var_properties.geographic_units[0]
        grid_str = f'{geographic_units}{grid_version}'

        file_year = f"{year - start_year + 1:02d}"
        
        filename = f'MP2029_{sterm}_{gterm}_C000_U00_V00_SLA_N_{file_year}_{file_year}_W_{file_var}30.xyz.b'
        sterm_str = int(sterm[1:])
        gterm_str = int(gterm[1:])
        
        filepath = f'{base_icm}/output/{filename}'

        #model output (dem30.xyz.b) is Float32 meters, api (v0.56.0) output is Int32 millimeters
        input_dtype = np.int32 if var == 'lnd_type' else np.float32

        #read the output datatype independently of the api storage type 
        print(f"Reading {filepath}")
        data = read_fortran_array(filename=filepath, dtype=input_dtype)
        print("Data read complete")

        if var == 'elev':
            print("Calculating mm for elev")
            millimeters = data.astype(np.float64) * 1000.0 #this gobbles up memory oom will happen if not enough
            
            #round half away from zero, matching the api documentation of gdal behavior 
            #specifically see notes for _elev_mm_vrt function in migrate_to_long_format.py
            #example
            #-12.8 → 12.8 → 13.3 → 13 → -13
            # orig    abs   +0.5  floor  restore sign
            millimeters = np.copysign(np.floor(np.abs(millimeters) + 0.5), millimeters)
            data = millimeters.astype(np.int32) #may need future checks for nans here

        #api (v0.56.0) creates the uuid filename, year band description, and catalog entry
        previous_umask = os.umask(0o002)
        try:
            write_data(data=data,
                        base_path=base_path,
                        catalog_path=catalog_path,
                        variable=var,
                        time_unit=var_time_unit,
                        grid=grid_str,
                        model=model,
                        scenario_id=sterm_str,
                        model_group_id=gterm_str,
                        calendar_year=year
                        )
        finally:
            os.umask(previous_umask)

        print(f"Complete processing for {var}")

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

    postprocess_morph(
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
    
    
                




