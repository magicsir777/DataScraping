import os
import pandas as pd
import re

folder = r"C:\Users\Administrator\Desktop\比赛数据"

# 匹配合并 "XXXX年XX月.CSV" 或 "XXXX年X月.CSV"
date_pattern = re.compile(r'^\d{4}年\d{1,2}月\.CSV$', re.IGNORECASE)

all_files = []
for f in sorted(os.listdir(folder)):
    if date_pattern.match(f):
        full_path = os.path.join(folder, f)
        all_files.append(full_path)
        print(f'  匹配到日期文件: {f}')

print(f'\n共匹配 {len(all_files)} 个日期CSV文件')

# 逐个读取合并
dfs = []
for filepath in all_files:
    try:
        df = pd.read_csv(filepath, encoding='utf-8-sig')
        filename = os.path.basename(filepath)
        df['_来源文件'] = filename  # 加一列标记来源
        dfs.append(df)
        print(f'  读取 {filename}: {len(df)} 行')
    except Exception as e:
        print(f'  读取失败 {filepath}: {e}')

if len(dfs) > 0:
    merged = pd.concat(dfs, ignore_index=True)
    output_path = os.path.join(folder, '_合并结果.csv')
    merged.to_csv(output_path, index=False, encoding='utf-8-sig')
    print(f'\n✅ 合并完成! 总行数={len(merged)}，保存至:')
    print(output_path)
else:
    print('未读取到有效数据')
