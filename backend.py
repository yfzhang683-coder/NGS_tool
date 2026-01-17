import os
import subprocess
import sys
from pathlib import Path
import time
import json

# 获取当前脚本所在目录
BASE_DIR = Path(__file__).parent
SCRIPT_DIR = BASE_DIR / "scripts"

FLASH_EXE = "flash"
SEQKIT_EXE = "seqkit"
# 优先使用环境变量指定的 Python，可确保子进程在正确的conda环境中运行
PYTHON_CMD = os.environ.get("NGS_TOOL_PYTHON") or sys.executable

def run_cmd(cmd):
    """执行命令并返回 (success, message)"""
    try:
        print(f"[DEBUG] 执行命令: {cmd}")
        subprocess.check_call(cmd, shell=True)
        print(f"[DEBUG] 命令执行成功: {cmd}")
        return True, f"[Exec]: {cmd}"
    except subprocess.CalledProcessError as e:
        print(f"[DEBUG] 命令执行失败: {cmd}, 错误: {e}")
        return False, f"[Error]: {e}"

def ensure_dir(path):
    if not os.path.exists(path):
        print(f"[DEBUG] 创建目录: {path}")
        os.makedirs(path)
    else:
        print(f"[DEBUG] 目录已存在: {path}")

def reverse_complement(seq):
    """生成反向互补序列 (用于逻辑拼接)"""
    complement = {'A': 'T', 'C': 'G', 'G': 'C', 'T': 'A', 'N': 'N', 
                  'a': 't', 'c': 'g', 'g': 'c', 't': 'a', 'n': 'n'}
    return "".join(complement.get(base, base) for base in reversed(seq))

def run_ngs_analysis(data_package_path, barcode_excel_path="/assets/barcode.csv", progress=None, use_flash_merge=True):
    print(f"[DEBUG] 开始执行 run_ngs_analysis 函数")
    print(f"[DEBUG] 参数 data_package_path: {data_package_path}")
    print(f"[DEBUG] 参数 barcode_excel_path: {barcode_excel_path}")
    print(f"[DEBUG] 参数 use_flash_merge: {use_flash_merge}")
    
    logs = []
    
    def log(msg):
        print(f"[LOG] {msg}") 
        logs.append(msg)
        return msg
    root_path = Path(data_package_path)
    raw_dir = root_path / "00.mergeRawFq"
    output_dir = root_path / "03.Analysis_Results" 

    yield log(f"🚀 开始分析流程...")
    yield log(f"📂 数据包路径: {root_path}")
    yield log(f"📄 Barcode表: {barcode_excel_path}")
    yield log(f"⚙️ 拼接模式: {'Flash Overlap (物理重叠)' if use_flash_merge else 'Logical Concatenation (逻辑拼接)'}")

    if not raw_dir.exists():
        yield log(f"❌ 错误: 找不到 00.mergeRawFq 文件夹！")
        return

    sample_dirs = [d for d in raw_dir.iterdir() if d.is_dir()]
    if not sample_dirs:
        yield log(f"⚠️ 警告: 没有发现样本文件夹。")
        return

    total_samples = len(sample_dirs)
    yield log(f"📊 发现 {total_samples} 个样本")

    # 2. 循环处理
    for i, s_dir in enumerate(sample_dirs):
        sample_name = s_dir.name
        
        if progress:
            progress((i / total_samples), desc=f"处理 {sample_name}")
            
        yield log(f"\n{'='*10} 正在处理样本: {sample_name} ({i+1}/{total_samples}) {'='*10}")
        
        work_dir = output_dir / sample_name
        ensure_dir(work_dir)

        r1_files = list(s_dir.glob("*_raw_1.fq.gz"))
        r2_files = list(s_dir.glob("*_raw_2.fq.gz"))

        if not (r1_files and r2_files):
            yield log(f"⚠️ 跳过 {sample_name}: 缺少原始数据")
            continue

        r1_path = r1_files[0]
        r2_path = r2_files[0]
        
        yield log(f"📄 R1文件: {r1_path}")
        yield log(f"📄 R2文件: {r2_path}")

        # --- Step 1: 解压 ---
        local_r1 = work_dir / "raw_1.fq"
        local_r2 = work_dir / "raw_2.fq"
        
        if not local_r1.exists():
            yield log(f"Wait... 解压数据中...")
            status, msg = run_cmd(f"gunzip -c {r1_path} > {local_r1}")
            if not status:
                yield log(f"❌ 解压R1失败: {msg}")
            status, msg = run_cmd(f"gunzip -c {r2_path} > {local_r2}")
            if not status:
                yield log(f"❌ 解压R2失败: {msg}")
        else:
            yield log(f"✅ 解压文件已存在，跳过解压步骤")
        
        # --- Step 2: 序列拼接 (Flash 或 逻辑拼接) ---
        final_merged_fasta = work_dir / f"{sample_name}_merged.fa"
        
        if use_flash_merge:
            # === 分支 A: 使用 Flash 进行 Overlap 拼接 ===
            flash_prefix = "merged"
            cmd_flash = f"{FLASH_EXE} {local_r1} {local_r2} -o {flash_prefix} -d {work_dir} -M 150"
            yield log(f"🔄 [Flash模式] 开始Flash拼接...")
            status, msg = run_cmd(cmd_flash)
            if not status: 
                yield log(f"⚠️ Flash拼接失败: {msg}")

            flash_out_fastq = work_dir / f"{flash_prefix}.extendedFrags.fastq"
            
            yield log(f"📄 Flash输出文件: {flash_out_fastq}")
            
            # 检查与转换
            use_flash = flash_out_fastq.exists() and flash_out_fastq.stat().st_size > 0
            yield log(f"🔍 Flash输出文件存在: {flash_out_fastq.exists()}, 大小: {flash_out_fastq.stat().st_size if flash_out_fastq.exists() else 0} bytes")
            
            if use_flash:
                yield log(f"✅ Flash 拼接成功。转换为 FASTA...")
                status, msg = run_cmd(f"{SEQKIT_EXE} fq2fa {flash_out_fastq} > {final_merged_fasta}")
                if not status:
                    yield log(f"❌ FASTQ转FASTA失败: {msg}")
            else:
                yield log(f"⚠️ Flash 结果不佳，尝试 Python Fallback...")
                fallback_script = SCRIPT_DIR / "merge_fallback.py"
                cmd_fallback = f"{PYTHON_CMD} {fallback_script} {local_r1} {local_r2} {final_merged_fasta}"
                status, msg = run_cmd(cmd_fallback)
                if not status: 
                    yield log(f"❌ Python拼接失败: {msg}")
        
        else:
            # === 分支 B: 使用 Python 进行逻辑拼接 (R1 + Linker + RC(R2)) ===
            yield log(f"🔄 [逻辑模式] 正在执行无重叠拼接: R1 + NNNNNN + RC(R2)...")
            try:
                count_merged = 0
                # local_r1 和 local_r2 已经是解压后的文本文件
                with open(local_r1, 'r') as f1, open(local_r2, 'r') as f2, open(final_merged_fasta, 'w') as out_fa:
                    while True:
                        # 同步读取 FastQ 格式 (4行一组)
                        h1, s1, _, _ = f1.readline(), f1.readline(), f1.readline(), f1.readline()
                        h2, s2, _, _ = f2.readline(), f2.readline(), f2.readline(), f2.readline()
                        
                        if not h1 or not h2: 
                            break
                        
                        s1 = s1.strip()
                        s2 = s2.strip()
                        
                        # 逻辑拼接
                        linker = "NNNNNN"
                        merged_seq = s1 + linker + reverse_complement(s2)
                        
                        # 使用 R1 的 ID，去掉开头的 @
                        seq_id = h1.strip()[1:].split()[0]
                        out_fa.write(f">{seq_id}_concatenated\n{merged_seq}\n")
                        count_merged += 1
                        
                yield log(f"✅ 逻辑拼接完成，共处理 {count_merged} 条序列")
                yield log(f"📄 最终FASTA文件: {final_merged_fasta}")
                
            except Exception as e:
                yield log(f"❌ Python逻辑拼接失败: {str(e)}")


        # --- Step 4: Barcode 拆分 ---
        yield log(f"🔍 正在进行 Barcode 拆分...")
        split_script = SCRIPT_DIR / "barcode_split.py"
        split_prefix = work_dir / "Result"
        
        cmd_split = (
            f"{PYTHON_CMD} {split_script} "
            f"--excel {barcode_excel_path} "
            f"--input {final_merged_fasta} "
            f"--prefix {split_prefix}"
        )
        status, msg = run_cmd(cmd_split)
        
        if status:
            yield log(f"🎉 样本 {sample_name} 拆分完成！")
        else:
            yield log(f"❌ 拆分步骤报错: {msg}")

        # 检查拆分结果
        split_files = list(work_dir.glob("Result_barcode*.fasta"))
        unmatched_file = work_dir / "Result_unmatched.fasta"
        if unmatched_file.exists():
            split_files.append(unmatched_file)
            
        yield log(f"📊 拆分结果统计:")
        yield log(f"   找到 {len(split_files)} 个拆分文件")
        
        # 显示前几个文件的大小
        for split_file in split_files[:5]:
            size = split_file.stat().st_size
            yield log(f"   文件 {split_file.name}: {size} bytes")
            
        if len(split_files) > 5:
            yield log(f"   ... 还有 {len(split_files) - 5} 个文件")

        # =========================================================
        # --- Step 5: 为每个Barcode生成序列去重统计 ---
        # =========================================================
        yield log(f"📊 正在为每个Barcode生成序列去重统计...")
        
        # 查找所有拆分后的fasta文件
        split_files = list(work_dir.glob("Result_barcode*.fasta"))
        unmatched_file = work_dir / "Result_unmatched.fasta"
        if unmatched_file.exists():
            split_files.append(unmatched_file)
        
        if not split_files:
            yield log(f"⚠️ 未找到任何拆分后的文件，跳过去重统计")
        else:
            yield log(f"📄 找到 {len(split_files)} 个拆分文件")
            
            for split_file in split_files:
                # 获取文件名（不含扩展名）作为barcode名称
                barcode_name = split_file.stem  # 例如: Result_barcode1_ATCGATCGTGCATGCA
                
                # 检查文件是否为空
                if split_file.stat().st_size == 0:
                    yield log(f"⚠️ {barcode_name} 文件为空，跳过统计")
                    continue
                
                # 创建以barcode命名的目录
                barcode_dir = work_dir / barcode_name
                ensure_dir(barcode_dir)
                
                # 输出文件名
                counted_fasta = barcode_dir / f"{barcode_name}_counts.fa"
                count_report = barcode_dir / f"{barcode_name}_count_report.md"
                
                # 对每个barcode文件进行统计
                count_script = SCRIPT_DIR / "count.py"
                if count_script.exists():
                    # 首先截取每个序列的前50bp
                    trimmed_file = barcode_dir / f"{barcode_name}_trimmed50bp.fasta"
                    yield log(f"✂️ 正在截取 {barcode_name} 序列的前50bp...")
                    
                    try:
                        with open(split_file, 'r') as input_f, open(trimmed_file, 'w') as output_f:
                            for line in input_f:
                                if line.startswith('>'):
                                    # 保持header行不变
                                    output_f.write(line)
                                else:
                                    # 截取序列的前50bp
                                    sequence = line.strip()
                                    if len(sequence) > 50:
                                        sequence = sequence[:50]
                                    output_f.write(sequence + '\n')
                        
                        yield log(f"✅ {barcode_name} 序列截取完成，现在进行统计...")
                        
                        # 使用截取后的文件进行统计
                        cmd_count = f"{PYTHON_CMD} {count_script} {trimmed_file} {counted_fasta}"
                        status, msg = run_cmd(cmd_count)
                        if status:
                            yield log(f"✅ {barcode_name} 统计完成！结果已生成: {counted_fasta.name}")
                            # 生成Markdown报告
                            try:
                                generate_count_report(counted_fasta, count_report)
                                yield log(f"✅ {barcode_name} Markdown报告已生成: {count_report.name}")
                            except Exception as e:
                                yield log(f"❌ {barcode_name} 生成Markdown报告失败: {str(e)}")
                        else:
                            yield log(f"❌ {barcode_name} 统计脚本出错: {msg}")
                    except Exception as e:
                        yield log(f"❌ {barcode_name} 截取序列时出错: {str(e)}")
                else:
                    yield log(f"⚠️ 未找到 scripts/count.py，跳过 {barcode_name} 的统计")
        # =========================================================

    yield log(f"\n✅✅✅ 所有分析任务已完成！结果保存在: {output_dir}")

def search_sequences_in_results(data_package_path, query_sequences, selected_samples, selected_barcodes, progress=None, search_range=None):
    """
    在分析结果中搜索指定的序列 (保持原有逻辑不变)
    """
    print(f"[DEBUG] 开始执行 search_sequences_in_results 函数")
    
    def log(msg):
        print(f"[LOG] {msg}")
        return msg
    
    # 1. 路径解析
    root_path = Path(data_package_path)
    output_dir = root_path / "03.Analysis_Results"
    
    yield log(f"🔍 开始在结果中搜索序列...")
    yield log(f"📂 数据包路径: {root_path}")
    
    if not output_dir.exists():
        yield log(f"❌ 错误: 找不到 03.Analysis_Results 文件夹！")
        return
    
    # 获取选定的样本目录
    sample_dirs = [d for d in output_dir.iterdir() if d.is_dir() and d.name in selected_samples]
    if not sample_dirs:
        yield log(f"⚠️ 警告: 没有找到选定的样本文件夹。")
        return
    
    total_samples = len(sample_dirs)
    yield log(f"📊 发现 {total_samples} 个选定样本")
    
    # 为每个查询序列创建结果存储
    query_results = {seq: {} for seq in query_sequences}
    
    # 存储每个barcode的总序列数
    barcode_totals = {}
    
    # 2. 遍历每个样本
    for i, sample_dir in enumerate(sample_dirs):
        sample_name = sample_dir.name
        
        if progress:
            progress((i / total_samples), desc=f"处理 {sample_name}")
            
        yield log(f"\n{'='*10} 正在搜索样本: {sample_name} ({i+1}/{total_samples}) {'='*10}")
        
        # 查找该样本的选定barcode目录
        barcode_dirs = [d for d in sample_dir.iterdir() 
                       if d.is_dir() and d.name.startswith("Result_")]
        
        # 过滤选定的barcode
        filtered_barcode_dirs = []
        for barcode_dir in barcode_dirs:
            parts = barcode_dir.name.split("_")
            if len(parts) >= 2 and parts[1].startswith("barcode"):
                barcode_num = parts[1].replace("barcode", "")
                if barcode_num in selected_barcodes:
                    filtered_barcode_dirs.append(barcode_dir)
        
        yield log(f"📁 找到 {len(filtered_barcode_dirs)} 个选定的barcode目录")
        
        # 遍历每个选定的barcode目录
        for barcode_dir in filtered_barcode_dirs:
            barcode_name = barcode_dir.name
            
            # 查找该barcode的统计文件
            counted_fasta = barcode_dir / f"{barcode_name}_counts.fa"
            
            if not counted_fasta.exists():
                yield log(f"⚠️ 未找到统计文件: {counted_fasta}")
                continue
                
            yield log(f"📄 处理文件: {counted_fasta.name}")
            
            # 计算该barcode的总序列数
            barcode_total_count = 0
            try:
                with open(counted_fasta, 'r') as f:
                    for line in f:
                        if line.startswith(">"):
                            parts = line.strip().split('\t')
                            if len(parts) >= 2 and parts[1].startswith("Count_"):
                                count = int(parts[1].split("_")[1])
                                barcode_total_count += count
            except Exception as e:
                yield log(f"❌ 读取文件 {counted_fasta} 时出错: {str(e)}")
                continue
                
            barcode_key_for_totals = f"{sample_name}:{barcode_name}"
            barcode_totals[barcode_key_for_totals] = barcode_total_count
            yield log(f"   该barcode总序列数: {barcode_total_count}")
            
            # 读取统计文件并搜索序列
            try:
                with open(counted_fasta, 'r') as f:
                    sequence = ""
                    header = ""
                    for line in f:
                        line = line.strip()
                        if line.startswith(">"):
                            # 处理上一个序列
                            if header and sequence:
                                parts = header.split('\t')
                                if len(parts) >= 2:
                                    count_part = parts[1]
                                    if count_part.startswith("Count_"):
                                        count = int(count_part.split("_")[1])
                                        
                                        # 检查是否匹配任何查询序列
                                        for query_seq in query_sequences:
                                            cleaned_sequence = sequence.replace('\n', '').replace('\r', '')
                                            # 如果指定了搜索范围，只在该范围内搜索
                                            if search_range and isinstance(search_range, (list, tuple)):
                                                start, end = search_range
                                                try:
                                                    subseq = cleaned_sequence[start:end]
                                                except Exception:
                                                    subseq = cleaned_sequence
                                            else:
                                                subseq = cleaned_sequence

                                            if query_seq in subseq:
                                                if sample_name not in query_results[query_seq]:
                                                    query_results[query_seq][sample_name] = {}
                                                if barcode_name not in query_results[query_seq][sample_name]:
                                                    query_results[query_seq][sample_name][barcode_name] = []

                                                query_results[query_seq][sample_name][barcode_name].append({
                                                    'header': header,
                                                    'sequence': cleaned_sequence,
                                                    'count': count,
                                                    'length': len(cleaned_sequence)
                                                })
                            
                            header = line
                            sequence = ""
                        else:
                            sequence += line
                    
                    # 处理最后一个序列
                    if header and sequence:
                        parts = header.split('\t')
                        if len(parts) >= 2:
                            count_part = parts[1]
                            if count_part.startswith("Count_"):
                                count = int(count_part.split("_")[1])
                                
                                for query_seq in query_sequences:
                                    cleaned_sequence = sequence.replace('\n', '').replace('\r', '')
                                    if query_seq in cleaned_sequence:
                                        if sample_name not in query_results[query_seq]:
                                            query_results[query_seq][sample_name] = {}
                                        if barcode_name not in query_results[query_seq][sample_name]:
                                            query_results[query_seq][sample_name][barcode_name] = []
                                        
                                        query_results[query_seq][sample_name][barcode_name].append({
                                            'header': header,
                                            'sequence': cleaned_sequence,
                                            'count': count,
                                            'length': len(cleaned_sequence)
                                        })
                                        
            except Exception as e:
                yield log(f"❌ 读取文件 {counted_fasta} 时出错: {str(e)}")
                continue
    
    # 生成结果报告
    yield log(f"\n{'='*20} 搜索完成，生成报告 {'='*20}")
    
    barcode_results = {}
    
    for query_seq_idx, query_seq in enumerate(query_sequences):
        yield log(f"\n🔍 查询序列 {query_seq_idx+1}: {query_seq}")
        
        if not query_results[query_seq]:
            yield log(f"  ❌ 未找到匹配项")
            continue
            
        for sample_name in selected_samples:
            if sample_name not in query_results[query_seq]:
                continue
                
            for barcode_num in selected_barcodes:
                barcode_key = f"Result_barcode{barcode_num}_"
                matching_barcodes = [k for k in query_results[query_seq][sample_name].keys() if k.startswith(barcode_key)]
                
                if not matching_barcodes:
                    continue
                    
                for barcode_name in matching_barcodes:
                    matches = query_results[query_seq][sample_name][barcode_name]
                    barcode_key_for_totals = f"{sample_name}:{barcode_name}"
                    
                    for match in matches:
                        barcode_result_key = f"{sample_name}:{barcode_name}"
                        if barcode_result_key not in barcode_results:
                            barcode_results[barcode_result_key] = {
                                'sample_name': sample_name,
                                'barcode_name': barcode_name,
                                'total_sequences': barcode_totals.get(barcode_key_for_totals, 0),
                                'matches': []
                            }
                        
                        barcode_results[barcode_result_key]['matches'].append({
                            'query_seq_idx': query_seq_idx+1,
                            'query_seq': query_seq,
                            'sequence': match['sequence'],
                            'count': match['count'],
                            'length': match['length']
                        })
    
    for barcode_result_key, barcode_result in barcode_results.items():
        sample_name = barcode_result['sample_name']
        barcode_name = barcode_result['barcode_name']
        total_sequences = barcode_result['total_sequences']
        matches = barcode_result['matches']
        
        yield log(f"\n📦 样本: {sample_name}")
        yield log(f"🏷️  Barcode: {barcode_name}")
        yield log(f"📊 该barcode总序列数: {total_sequences}")
        
        if total_sequences == 0:
            yield log(f"  ⚠️  总序列数为0，无法计算百分比")
            continue
            
        query_stats = {}
        for match in matches:
            query_idx = match['query_seq_idx']
            if query_idx not in query_stats:
                query_stats[query_idx] = {
                    'query_seq': match['query_seq'],
                    'total_count': 0
                }
            query_stats[query_idx]['total_count'] += match['count']
        
        for query_idx, stats in query_stats.items():
            percentage = (stats['total_count'] / total_sequences) * 100
            yield log(f"  🔍 查询序列 {query_idx}: 丰度 {stats['total_count']}, 占比 {percentage:.2f}%")

        # 输出一个紧凑的汇总，便于快速查看各查询序列在该barcode下的丰度
        try:
            summary_parts = []
            for qidx, stats in sorted(query_stats.items()):
                pct = (stats['total_count'] / total_sequences) * 100 if total_sequences > 0 else 0.0
                summary_parts.append(f"Q{qidx}:{stats['total_count']}({pct:.2f}%)")
            if summary_parts:
                yield log("  📌 Barcode 汇总: " + ", ".join(summary_parts))
        except Exception:
            pass

        # 不再在日志中逐条列出匹配序列，避免日志过长

    # 尝试将结构化结果保存为 JSON，便于前端展示表格和下载
    try:
        seq_dir = output_dir / "sequence_searches"
        seq_dir.mkdir(exist_ok=True)
        ts = int(time.time())
        out_file = seq_dir / f"search_result_{ts}.json"
        serializable = {
            'query_sequences': query_sequences,
            'barcode_results': barcode_results
        }
        with open(out_file, 'w') as jf:
            json.dump(serializable, jf, ensure_ascii=False, indent=2)
        yield log(f"🔔 结构化结果已保存: {out_file}")
    except Exception as e:
        yield log(f"⚠️ 无法保存结构化结果: {e}")

def generate_count_report(counted_fasta, report_file):
    """生成序列丰度统计的Markdown报告"""
    print(f"[DEBUG] 开始生成统计报告: {report_file}")
    
    # 读取统计后的FASTA文件
    sequence_counts = []
    try:
        with open(counted_fasta, 'r') as f:
            sequence = ""
            header = ""
            for line in f:
                line = line.strip()
                if line.startswith(">"):
                    if header and sequence:
                        parts = header.split('\t')
                        if len(parts) >= 2:
                            seq_id = parts[0][1:]  # 去掉>符号
                            count_part = parts[1]
                            if count_part.startswith("Count_"):
                                count = int(count_part.split("_")[1])
                                sequence_counts.append((seq_id, count, len(sequence), sequence))
                    header = line
                    sequence = ""
                else:
                    sequence += line
            if header and sequence:
                parts = header.split('\t')
                if len(parts) >= 2:
                    seq_id = parts[0][1:]
                    count_part = parts[1]
                    if count_part.startswith("Count_"):
                        count = int(count_part.split("_")[1])
                        sequence_counts.append((seq_id, count, len(sequence), sequence))
    except Exception as e:
        print(f"[DEBUG] 读取统计文件失败: {e}")
        raise e

    # 生成Markdown报告
    try:
        with open(report_file, 'w') as f:
            f.write(f"# 序列丰度统计报告\n\n")
            f.write(f"## 统计摘要\n\n")
            f.write(f"- 总序列种类数: {len(sequence_counts)}\n")
            f.write(f"- 总序列数量: {sum(count for _, count, _, _ in sequence_counts)}\n\n")
            
            f.write(f"## 丰度排行Top 20\n\n")
            f.write(f"| 排名 | 序列ID | 长度 | 出现次数 | 序列 |\n")
            f.write(f"|------|--------|------|----------|------|\n")
            
            sorted_counts = sorted(sequence_counts, key=lambda x: x[1], reverse=True)
            for i, (seq_id, count, length, sequence) in enumerate(sorted_counts[:20]):
                displayed_sequence = sequence[:30] + "..." if len(sequence) > 30 else sequence
                f.write(f"| {i+1} | {seq_id} | {length} | {count} | {displayed_sequence} |\n")
            
            f.write(f"\n## 完整统计\n\n")
            f.write(f"详细统计信息见文件: [{counted_fasta.name}](./{counted_fasta.name})\n")
            
        print(f"[DEBUG] 报告生成完成: {report_file}")
    except Exception as e:
        print(f"[DEBUG] 生成报告失败: {e}")
        raise e