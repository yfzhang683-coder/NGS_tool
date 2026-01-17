#!/usr/bin/env python3

import os
import pandas as pd

# 创建assets目录
assets_dir = os.path.join(os.path.dirname(__file__), "assets")
os.makedirs(assets_dir, exist_ok=True)

# 创建示例barcode.xlsx文件
barcode_data = {
    'F_barcode': ['ATCGATCG', 'GCTAGCTA', 'TTTTTTTT'],
    'R_barcode': ['TGCATGCA', 'CGATCGAT', 'AAAAAAAA']
}

df = pd.DataFrame(barcode_data)
barcode_file = os.path.join(assets_dir, "barcode.xlsx")
df.to_excel(barcode_file, index=False)

print(f"已创建示例Barcode文件: {barcode_file}")
print("内容:")
print(df)