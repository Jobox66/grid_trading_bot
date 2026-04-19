import glob
import os

list_of_files = glob.glob('d:/_Code/00_Project/grid_trading_bot/logs/*.log') 
latest_file = max(list_of_files, key=os.path.getctime)
print(f"Reading: {latest_file}")

with open(latest_file, 'r', encoding='utf-8', errors='ignore') as f:
    count = 0
    for line in f:
        print(line.strip())
        count += 1
        if count >= 300:
            break
