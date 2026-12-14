#!/usr/bin/env bash
# Title: SSID Pool Manager
# Author: Lenart Bucar
# Version: 1.1
# Category: general
# Description: Save and restore different SSID pools to files.


POOL_DIR="/root/loot/pools"

CONFIRMATION_DIALOG "Manage multiple SSID pools"

mkdir -p "$POOL_DIR"

while true; do

    LOG
    LOG "-----------------------"
    LOG "Please select an action"
    
    ACTION=$(LIST_PICKER "SSID Pool manager" \
                         "Save pool to file" \
                         "Append pool from file" \
                         "Override pool from file" \
                         "Exit payload" \
                         "Save pool to file") || exit 0
    
    LOG "Selected action: ${ACTION}"
    
    case $ACTION in
        "Exit payload")
            LOG "Exiting"
            exit 0
            ;;
        
        "Save pool to file")
            FILENAME=$(TEXT_PICKER "Enter desired filename" "default")
            
            LOG "Attempting to save into ${FILENAME}"
            
            TARGET_FILE="${POOL_DIR}/${FILENAME}"
            
            FILE_ACTION="Override"
            
            if [ -e "$TARGET_FILE" ]; then
                FILE_ACTION=$(LIST_PICKER "File already exists!" \
                                          "Cancel" \
                                          "Override" \
                                          "Append" \
                                          "Cancel")
                LOG "Selected: ${FILE_ACTION}"
            fi
            
            case $FILE_ACTION in
                "Cancel")
                    continue
                    ;;
                "Override")
                    PINEAPPLE_SSID_POOL_LIST > $TARGET_FILE
                    ;;
                "Append")
                    PINEAPPLE_SSID_POOL_LIST >> $TARGET_FILE
                    ;;
            esac
            ;;
        
        "Append pool from file" | "Override pool from file")
            mapfile -t FILE_LIST < <(find $POOL_DIR -mindepth 1 -maxdepth 1 -type f)
            
            FILENAMES=()
            
            if [ ${#FILE_LIST[@]} -eq 0 ]; then
                LOG "No stored SSID pools found"
                PROMPT "No stored SSID pools found"
                continue
            fi
            
            for FILE in "${FILE_LIST[@]}"; do
                NAME=$(basename "${FILE}.x" ".x")
                FILENAMES+=("$NAME")
            done
            
            SELECTED=$(LIST_PICKER "Select the list" "${FILENAMES[@]}" "${FILENAMES[0]}") || continue
            
            if [ "${ACTION}" -eq "Override pool from file" ]; then
                PINEAPPLE_SSID_POOL_CLEAR
                LOG "Clearing SSID Pool"
            fi
            
            SOURCE_FILE="${POOL_DIR}/${SELECTED}"
            
            PINEAPPLE_SSID_POOL_ADD_FILE "$SOURCE_FILE"
            LOG "Adding into the pool from file $SOURCE_FILE"
            PROMPT "Loaded pool ${SOURCE_FILE}"
            ;;
    esac

done

#########################################