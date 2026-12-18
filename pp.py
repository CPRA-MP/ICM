import numpy as np
import subprocess
import os
import datetime as dt
from pathlib import Path

par_dir = os.getcwd()

inputs = np.genfromtxt('ICM_control.csv',dtype=str,comments='#',delimiter=',')

ecohydro_dir = os.path.normpath('%s/%s' % (par_dir,inputs[1,1].lstrip().rstrip()))
wetland_morph_dir = os.path.normpath('%s/%s' % (par_dir,inputs[2,1].lstrip().rstrip()))
vegetation_dir = os.path.normpath('%s/%s' % (par_dir,inputs[3,1].lstrip().rstrip()))

startyear = int(inputs[34,1].lstrip().rstrip())
endyear = int(inputs[35,1].lstrip().rstrip())

mpterm = inputs[52,1].lstrip().rstrip()
sterm = inputs[53,1].lstrip().rstrip()
gterm = inputs[54,1].lstrip().rstrip()
cterm = inputs[55,1].lstrip().rstrip()
uterm = inputs[56,1].lstrip().rstrip()
vterm = inputs[57,1].lstrip().rstrip()
rterm = inputs[58,1].lstrip().rstrip()

convert_output = int(inputs[76,1].lstrip().rstrip())
cpra_api = inputs[77,1].lstrip().rstrip()
main_path = inputs[78,1].lstrip().rstrip()
model = inputs[79,1].lstrip().rstrip()
grid_version = inputs[80,1].lstrip().rstrip()
script_version = inputs[81,1].lstrip().rstrip()
MPD_share = inputs[82,1].lstrip().rstrip() 


year = 2025

if convert_output == 1:
    try:
        print(f"Postprocessing {year}")

        script_success = True
        transfer = True
        
        #Run info for temporary dir
        output_dir_name = f"{gterm}_{sterm}_{year}"

        scratch_space = os.environ.get("SCRATCH")
        
        if not scratch_space:
            raise RuntimeError("SCRATCH environment variable is not defined.")
        
        #Scratch location for output
        temp_path = f"{scratch_space}/export_{output_dir_name}"
        temp_data = f"{temp_path}/data/"
        temp_catalog = f"{temp_path}/catalog/"

        if os.path.isdir(temp_data) or os.path.isdir(temp_catalog):
            print(f"Duplicate {output_dir_name} detected in: {scratch_space}")
            append_dir = '%s_%s' % (os.environ.get('USER',os.environ.get('USERNAME')),dt.datetime.now().strftime('%Y%m%d_%H%M%S'))
            print(f"Output for this model year will be timestamped with: {append_dir}")
            Path(f"_DUPLICATE_SCRATCH_{output_dir_name}").touch() #notification file in run folder
            temp_path = f"{scratch_space}/export_{output_dir_name}_{append_dir}"
            temp_data = f"{temp_path}/data/"
            temp_catalog = f"{temp_path}/catalog/"
            transfer = False
        
        #Create temporary dirs in SCRATCH
        os.makedirs(temp_data)
        os.makedirs(temp_catalog)

        scripts = {
            "hydro": [ecohydro_dir, f"{main_path}/{script_version}/postprocess_hydro.py"],
            "veg_ffibs_cvg": [vegetation_dir, f"{main_path}/{script_version}/postprocess_ffibs_cvg.py"],
            "veg_ffibs_scr": [vegetation_dir, f"{main_path}/{script_version}/postprocess_ffibs_scr.py"],
            "veg_spec": [vegetation_dir, f"{main_path}/{script_version}/postprocess_vegty.py"],
            "morph": [wetland_morph_dir, f"{main_path}/{script_version}/postprocess_morph.py"]
            }

        for key,value in scripts.items():

            try:
                base_icm = value[0]
                script_path = value[1]

                command = [
                    str(cpra_api), #cpra api is needed for correct py env
                    str(script_path),
                    "--out_path", str(temp_path),
                    "--year", str(year),
                    "--base_icm", str(base_icm),
                    "--model", str(model),
                    "--grid_version", str(grid_version),
                    "--start_year", str(startyear),
                    "--sterm", str(sterm),
                    "--gterm", str(gterm)
                ]

                print(command)

                script_result = subprocess.run(command)

                if script_result.returncode == 0:
                    print(f"{key}: Postprocessing successful!")
                else:
                    print(f"{key}: Postprocessing failed with exit code {script_result.returncode}")
                    script_success = False

            except Exception as e:
                print(f"{key}: Postprocessing failed: {e}")
                script_success = False

        #Local storage
        cpra_shared = cpra_api.rsplit("/", 2)[0]
        data_path = f"{cpra_shared}/data"
        catalog_path = f"{cpra_shared}/catalog"

        local_data_dir = f"{data_path}/{output_dir_name}/"
        local_catalog_dir = f"{catalog_path}/{output_dir_name}/"

        os.mkdir(local_data_dir)
        os.mkdir(local_catalog_dir)

        #Local data transfer
        cmd_data = ["rsync", "-rt", temp_data, local_data_dir]
        print(cmd_data)
        local_data_result = subprocess.run(cmd_data)

        if local_data_result.returncode == 0:
            print("Local Data Transfer: Sync successful!")
        else:
            print(f"Local Data Transfer: Sync failed with exit code {local_data_result.returncode}")

        #Local catalog transfer
        cmd_catalog = ["rsync", "-rt", temp_catalog, local_catalog_dir]
        local_catalog_result = subprocess.run(cmd_catalog)

        if local_catalog_result.returncode == 0:
            print("Local Catalog Transfer: Sync successful!")
        else:
            print(f"Local Catalog Transfer: Sync failed with exit code {local_catalog_result.returncode}")

        #Data transfer to portal
        if transfer and script_success and local_data_result.returncode == 0 and local_catalog_result.returncode == 0:
            data_dest = f"{MPD_share}/data/"
            catalog_dest = f"{MPD_share}/catalog/"

            if not data_dest or not catalog_dest:
                raise RuntimeError("Portal destination variables are not defined.")

            cmd_transfer_data = ["rsync", "-rt", local_data_dir, data_dest]
            transfer_data = subprocess.run(cmd_transfer_data)

            if transfer_data.returncode == 0:
                print("Data transfer to portal: Sync successful!")

                cmd_transfer_catalog = ["rsync", "-rt", local_catalog_dir, catalog_dest]
                transfer_catalog = subprocess.run(cmd_transfer_catalog)

                if transfer_catalog.returncode == 0:
                    print("Catalog transfer to portal: Sync successful!")
                else:
                    print(f"Catalog transfer to portal: Sync failed with exit code {transfer_catalog.returncode}")

            else:
                print(f"Data transfer to portal: Sync failed with exit code {transfer_data.returncode}")
                print("Catalog transfer to portal skipped.")

        else:
            print("Portal transfer skipped due to postprocessing or local transfer failures.")

    except Exception as e:
        print(f"ERROR: Postprocessing workflow failed for year {year}: {e}")
        print(f"Remaining postprocessing operations skipped for year {year}.")
