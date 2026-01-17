import streamlit as st
import os
import sys
import logging
import subprocess
from urllib.parse import urlparse
from backend import run_ngs_analysis, search_sequences_in_results
import json
import pandas as pd


st.set_page_config(page_title="NGS Auto Analysis (Streamlit)", layout='wide')

LOG_FILE = os.path.join(os.path.dirname(__file__), 'app_streamlit.log')
logger = logging.getLogger('ngs_streamlit')
logger.setLevel(logging.DEBUG)
if not logger.handlers:
    fh = logging.FileHandler(LOG_FILE)
    fh.setLevel(logging.DEBUG)
    formatter = logging.Formatter('%(asctime)s %(levelname)s: %(message)s')
    fh.setFormatter(formatter)
    logger.addHandler(fh)

def log(msg, level='info'):
    """Log to streamlit screen and file"""
    if level == 'debug':
        logger.debug(msg)
    elif level == 'error':
        logger.error(msg)
    else:
        logger.info(msg)
    return msg


def list_available_samples(data_path):
    """Scan 03.Analysis_Results for available samples"""
    out = []
    results_root = os.path.join(data_path, '03.Analysis_Results')
    if not os.path.exists(results_root):
        return out
    for name in os.listdir(results_root):
        p = os.path.join(results_root, name)
        if os.path.isdir(p) and name != 'sequence_searches':
            out.append(name)
    return sorted(out)


def list_barcodes_for_sample(data_path, sample):
    """Scan a sample folder under 03.Analysis_Results for Result_barcode files and extract barcode numbers"""
    barcode_nums = set()
    sample_dir = os.path.join(data_path, '03.Analysis_Results', sample)
    if not os.path.exists(sample_dir):
        return []
    for fn in os.listdir(sample_dir):
        if fn.startswith('Result_barcode'):
            parts = fn.split('_')
            if len(parts) >= 2 and parts[1].startswith('barcode'):
                num = parts[1].replace('barcode', '')
                if num.isdigit():
                    barcode_nums.add(num)
    return sorted(list(barcode_nums), key=lambda x: int(x))


st.title("🧬 NGS 自动化分析工具 (Streamlit)")

tab0, tab1, tab2 = st.tabs(["数据下载 (Download)", "分析 (Analysis)", "序列查询 (Query)"])

with tab0:
    st.header('数据下载')
    tosutil_path = st.text_input('tosutil 路径', value='/data/zhutong/tosutil', key='tosutil_path')
    # 简单模式：只需粘贴分享页面 URL
    st.subheader('简单模式（分享链接）')
    simple_share_url = st.text_input('分享页面 URL（document-share 链接）', key='simple_share_url')
    dest_dir = st.text_input('目标本地目录', value='/data/zhutong', key='download_dest_dir')
    start_dl_simple = st.button('一键下载（share-cp 模式）')

    st.divider()
    st.subheader('高级模式（tos:// 或 预签名 URL）')
    src_url = st.text_input('源 URL (tos://bucket/key 或 tos://bucket/prefix 或 预签名 https://...)', key='download_src_url')
    filename_hint = st.text_input('保存文件名（用于下载单个对象或预签名URL；留空则自动推断）', value='', key='download_filename')
    col_dl1, col_dl2, col_dl3 = st.columns(3)
    with col_dl1:
        dl_recursive = st.checkbox('递归(-r)', value=False, key='download_recursive')
    with col_dl2:
        dl_force = st.checkbox('强制覆盖(-f)', value=True, key='download_force')
    with col_dl3:
        dl_flat = st.checkbox('扁平化(-flat)', value=False, key='download_flat')
    include_pat = st.text_input('include 过滤（示例: *.fa）', value='', key='download_include')
    exclude_pat = st.text_input('exclude 过滤（示例: *.tmp）', value='', key='download_exclude')
    start_dl = st.button('开始下载（高级模式）')

    dl_log = st.empty()

    def _ensure_executable(path):
        try:
            if os.path.exists(path) and not os.access(path, os.X_OK):
                os.chmod(path, os.stat(path).st_mode | 0o111)
            return os.path.exists(path) and os.access(path, os.X_OK)
        except Exception:
            return False

    def _run_and_stream(cmd):
        logs = ''
        try:
            proc = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in proc.stdout:
                logs += line
                dl_log.text_area('下载日志', value=logs[-20000:], height=300)
            rc = proc.wait()
            return rc, logs
        except Exception as e:
            return -1, str(e)

    def _pick_new_folder(dest_root, before_set):
        try:
            if not os.path.isdir(dest_root):
                return None
            after_set = set(os.listdir(dest_root))
            diff = [name for name in (after_set - before_set)]
            # 选择差异集合中最新的目录
            candidates = []
            for name in diff:
                full = os.path.join(dest_root, name)
                if os.path.isdir(full):
                    candidates.append((full, os.path.getmtime(full)))
            if candidates:
                candidates.sort(key=lambda x: x[1], reverse=True)
                return candidates[0][0]
            # 若未检测到新增目录，尝试在目标根目录下选择最近修改的目录作为回退
            all_dirs = []
            for name in os.listdir(dest_root):
                full = os.path.join(dest_root, name)
                if os.path.isdir(full):
                    all_dirs.append((full, os.path.getmtime(full)))
            if all_dirs:
                all_dirs.sort(key=lambda x: x[1], reverse=True)
                return all_dirs[0][0]
        except Exception:
            return None
        return None

    # 简单模式执行：tosutil share-cp <share_url> <dest_dir> -r
    if start_dl_simple:
        if not tosutil_path or not _ensure_executable(tosutil_path):
            st.error(f"tosutil 不可执行或路径不存在: {tosutil_path}")
        elif not simple_share_url:
            st.error('请粘贴分享页面 URL')
        elif not dest_dir:
            st.error('请填写目标目录')
        else:
            dest_root = dest_dir.strip()
            before = set(os.listdir(dest_root)) if os.path.isdir(dest_root) else set()
            cmd = f"{tosutil_path} share-cp {simple_share_url.strip()} {dest_root} -r"
            st.info(f'执行命令: {cmd}')
            rc, logs = _run_and_stream(cmd)
            if rc == 0:
                st.success('下载完成')
                try:
                    # 自动将新增的下载目录填充到分析页的数据包根路径
                    picked = _pick_new_folder(dest_root, before)
                    st.session_state['analysis_data_path'] = picked or dest_root
                    # 同步到序列查询页路径
                    st.session_state['query_data_path'] = picked or dest_root
                    st.info(f"已自动填充到分析页路径: {st.session_state['analysis_data_path']}")
                except Exception:
                    pass
            else:
                st.error(f'下载失败，退出码 {rc}')

    # 高级模式执行
    if start_dl:
        if not tosutil_path or not _ensure_executable(tosutil_path):
            st.error(f"tosutil 不可执行或路径不存在: {tosutil_path}")
        elif not src_url:
            st.error('请填写源 URL')
        elif not dest_dir:
            st.error('请填写目标目录')
        else:
            # 构造命令
            cmd = None
            src = src_url.strip()
            dest = dest_dir.strip()
            before = set(os.listdir(dest)) if os.path.isdir(dest) else set()
            if src.startswith('tos://'):
                # tos:// 源到本地目录
                cmd_parts = [tosutil_path, 'cp', src, dest]
                if dl_recursive:
                    cmd_parts.append('-r')
                if dl_force:
                    cmd_parts.append('-f')
                if dl_flat:
                    cmd_parts.append('-flat')
                if include_pat:
                    cmd_parts.append(f"-include={include_pat.strip()}")
                if exclude_pat:
                    cmd_parts.append(f"-exclude={exclude_pat.strip()}")
                cmd = ' '.join(cmd_parts)
            elif src.startswith('http://') or src.startswith('https://'):
                # 预签名 URL 下载需要目标文件路径
                fname = filename_hint.strip()
                if not fname:
                    try:
                        p = urlparse(src)
                        base = os.path.basename(p.path) or 'downloaded_file'
                        fname = base
                    except Exception:
                        fname = 'downloaded_file'
                dest_file = os.path.join(dest, fname)
                cmd = f"{tosutil_path} cp {src} {dest_file}"
            else:
                st.error('源 URL 必须以 tos:// 或 http(s):// 开头')

            if cmd:
                st.info(f'执行命令: {cmd}')
                rc, logs = _run_and_stream(cmd)
                if rc == 0:
                    st.success('下载完成')
                    try:
                        picked = _pick_new_folder(dest, before)
                        st.session_state['analysis_data_path'] = picked or dest
                        st.session_state['query_data_path'] = picked or dest
                        st.info(f"已自动填充到分析页路径: {st.session_state['analysis_data_path']}")
                    except Exception:
                        pass
                else:
                    st.error(f'下载失败，退出码 {rc}')

with tab1:
    st.header('数据分析')
    data_path = st.text_input("数据包根目录路径 (Server Path)", value="/home/zhutong/111/20251223_ShangHaiJiaoTongDaXue-zhutong-1_1", key='analysis_data_path')
    use_flash = st.checkbox("使用 Flash (Overlap) 拼接", value=False)
    overwrite = st.checkbox("重新分析（删除已有结果）", value=False)
    run_btn = st.button("🚀 开始分析")

    log_box = st.empty()
    if run_btn:
        if not data_path or not os.path.exists(data_path):
            st.error(f"路径不存在: {data_path}")
        else:
            output_dir = os.path.join(data_path, "03.Analysis_Results")
            if os.path.exists(output_dir) and os.listdir(output_dir):
                if not overwrite:
                    st.warning("03.Analysis_Results 文件夹已存在且非空。勾选 '重新分析' 以删除后重新运行。")
                else:
                    import shutil
                    try:
                        shutil.rmtree(output_dir)
                        st.info("已删除旧的 03.Analysis_Results 文件夹，开始分析...")
                    except Exception as e:
                        st.error(f"删除现有结果失败: {e}")
                        raise

            logs = ''
            progress = st.progress(0)
            try:
                for idx, update in enumerate(run_ngs_analysis(data_path, os.path.join(os.path.dirname(__file__), "assets", "barcode.csv"), progress=None, use_flash_merge=use_flash)):
                    logs += update + "\n"
                    log(update)
                    # 显示日志的最后部分
                    log_box.code(logs[-20000:])
                    try:
                        progress.progress(min(100, int((idx % 100) + 1)))
                    except Exception:
                        pass
                st.success("分析完成，请查看 03.Analysis_Results 文件夹")
            except Exception as e:
                st.error(f"运行出错: {e}")
                log(f"Error during analysis: {e}", level='error')

with tab2:
    st.header('序列查询')
    q_data_path = st.text_input("数据包根目录路径 (Server Path)", value="/home/zhutong/111/20251223_ShangHaiJiaoTongDaXue-zhutong-1_1", key='query_data_path')
    # 直接加载样本列表，允许多选；根据所选样本汇总 barcode 列表并允许多选
    samples = list_available_samples(q_data_path) if q_data_path and os.path.exists(q_data_path) else []
    if not samples:
        st.warning('未在 03.Analysis_Results 中找到样本，或路径不存在。请先运行分析或检查路径')
    samples_sel = st.multiselect('选择样本', options=samples, default=samples[:1] if samples else [])

    # 汇总所选样本的 barcode 列表（并允许多选）
    barcode_sel = []
    if samples_sel:
        barcode_pool = set()
        for s in samples_sel:
            for b in list_barcodes_for_sample(q_data_path, s):
                barcode_pool.add(b)
        barcode_list_sorted = sorted(list(barcode_pool), key=lambda x: int(x) if str(x).isdigit() else x)
        if not barcode_list_sorted:
            st.warning('为所选样本未找到任何 barcode 结果文件')
        else:
            # 允许一键全选 / 清空，减少逐个点选的繁琐
            if 'barcode_multiselect' not in st.session_state:
                st.session_state['barcode_multiselect'] = barcode_list_sorted[:1]
            # 同步当前选项，移除已不存在的barcode
            st.session_state['barcode_multiselect'] = [b for b in st.session_state['barcode_multiselect'] if b in barcode_list_sorted]

            st.caption(f"可选 {len(barcode_list_sorted)} 个 Barcode，可分批添加")

            col_all, col_clear, col_range = st.columns(3)
            with col_all:
                if st.button('全选当前Barcode', key='btn_select_all_barcode'):
                    st.session_state['barcode_multiselect'] = barcode_list_sorted
            with col_clear:
                if st.button('清空选择', key='btn_clear_barcode'):
                    st.session_state['barcode_multiselect'] = []
            with col_range:
                # 分批添加：按序号区间批量勾选，避免一次全选 96 个
                max_idx = len(barcode_list_sorted)
                start_idx = st.number_input('区间起始 (1-based)', min_value=1, max_value=max_idx, value=1, step=1, key='barcode_range_start')
                end_idx = st.number_input('区间结束 (包含)', min_value=1, max_value=max_idx, value=min(max_idx, 12), step=1, key='barcode_range_end')
                if st.button('添加该区间', key='btn_add_range_barcode'):
                    s, e = sorted([int(start_idx), int(end_idx)])
                    batch = barcode_list_sorted[s-1:e]
                    # 去重合并到当前选择
                    merged = list(dict.fromkeys(st.session_state['barcode_multiselect'] + batch))
                    st.session_state['barcode_multiselect'] = merged
                    st.success(f"已添加 {len(batch)} 个 barcode")

            barcode_sel = st.multiselect(
                '选择Barcode编号 (可多选)',
                options=barcode_list_sorted,
                default=st.session_state['barcode_multiselect'],
                key='barcode_multiselect'
            )

    # 查询序列输入，支持自动生成 A->G 突变配对（Q1/Q2）
    if 'query_sequences_text' not in st.session_state:
        st.session_state['query_sequences_text'] = ''

    with st.expander('一键生成单碱基突变配对（自动填充 Q1/Q2）'):
        col_q1, col_pos, col_type, col_btn = st.columns([2, 1, 1, 1])
        with col_q1:
            auto_q1 = st.text_input('Q1 序列', key='auto_q1_input')
        with col_pos:
            auto_pos = st.number_input('突变位点 (1-based)', min_value=1, value=1, step=1, key='auto_pos_input')
        with col_type:
            mut_choice = st.selectbox('突变类型', ['A→G', 'C→T'], key='auto_mut_type')
        with col_btn:
            if st.button('生成并填充 Q1/Q2', key='btn_generate_ag_pair'):
                seq = (auto_q1 or '').strip().upper()
                pos = int(auto_pos) - 1
                if not seq:
                    st.warning('请输入 Q1 序列后再生成。')
                elif pos < 0 or pos >= len(seq):
                    st.warning('突变位点超出序列长度，请检查输入。')
                else:
                    # 根据选择的突变类型决定目标碱基
                    if mut_choice == 'A→G':
                        src_base, tgt_base = 'A', 'G'
                    else:
                        src_base, tgt_base = 'C', 'T'

                    if seq[pos] != src_base:
                        st.info(f'提示: 该位点原碱基为 {seq[pos]}，已按 {mut_choice} 要求强制改为 {tgt_base}。')
                    q2 = seq[:pos] + tgt_base + seq[pos+1:]
                    st.session_state['query_sequences_text'] = f"{seq}\n{q2}"
                    st.success('已自动生成 Q1/Q2 并填充到查询序列框。')

        # 上传Excel/CSV批量导入 Q1 和位点，并按所选突变类型生成Q2
        uploaded_file = st.file_uploader('上传Excel/CSV（仅识别前两列：序列、位点）', type=['xlsx', 'xls', 'csv'], key='auto_q1_excel')
        append_chk = st.checkbox('追加到当前查询框', value=True, key='auto_append_import')
        if uploaded_file and st.button('从文件导入并填充', key='btn_import_pairs'):
            name = uploaded_file.name.lower()
            df = None
            if name.endswith('.xlsx'):
                    # 需要 openpyxl
                    try:
                        df = pd.read_excel(uploaded_file, engine='openpyxl')
                    except ImportError:
                        st.error('读取文件失败: 缺少 openpyxl。请在 ngs-analysis 环境中安装 openpyxl。')
                        st.code('conda run -n ngs-analysis conda install -y openpyxl\n# 或\nconda run -n ngs-analysis pip install openpyxl')
                    except Exception as e:
                        st.error(f'读取 .xlsx 失败: {e}')
            elif name.endswith('.xls'):
                    st.error('当前不支持 .xls 读取，请将文件另存为 .xlsx 或导出为 .csv 再试。')
            else:
                    # CSV 无需额外依赖
                    try:
                        df = pd.read_csv(uploaded_file)
                    except Exception as e:
                        st.error(f'读取 .csv 失败: {e}')

            if df is not None:
                # 仅识别前两列：第一列为 DNA 序列，第二列为突变位点（1-based）
                if df.shape[1] < 2:
                    st.error('文件中缺少可用列（至少需要前两列：序列 与 位点）')
                else:
                    st.info('已按要求仅使用前两列（序列、位点），从第一行开始，遇空白行即停止。')
                    df2 = df.iloc[:, :2]
                    lines = []
                    pairs = 0
                    skipped = 0
                    for _, row in df2.iterrows():
                        raw_q1 = row.iloc[0]
                        raw_pos = row.iloc[1]
                        # 空白行（任一前两列为空或仅空白）则停止读取
                        if pd.isna(raw_q1) or pd.isna(raw_pos) or str(raw_q1).strip() == '' or str(raw_pos).strip() == '':
                            break
                        q1 = str(raw_q1).strip().upper()
                        try:
                            pos = int(str(raw_pos).strip()) - 1
                        except Exception:
                            skipped += 1
                            continue
                        if not q1 or pos < 0 or pos >= len(q1):
                            skipped += 1
                            continue

                        src_base, tgt_base = ('A', 'G') if mut_choice == 'A→G' else ('C', 'T')
                        q2 = q1[:pos] + tgt_base + q1[pos+1:]
                        lines.append(q1)
                        lines.append(q2)
                        pairs += 1

                    if lines:
                        base_txt = st.session_state.get('query_sequences_text', '')
                        combined = (base_txt + ("\n" if base_txt and append_chk else "") + "\n".join(lines)) if append_chk else "\n".join(lines)
                        st.session_state['query_sequences_text'] = combined.strip()
                        msg = f'已导入 {pairs} 对序列（共 {len(lines)} 行）。'
                        if skipped:
                            msg += f' 跳过 {skipped} 行（无效位点或超出长度）。'
                        st.success(msg + ' 已按所选突变类型生成配对的 Q2。')
                    else:
                        st.warning('未从文件中解析到有效记录或首行即为空白。')

    st.markdown('**查询序列 (每行一条)**')
    sequences = st.text_area("查询序列输入框", height=150, key='query_sequences_text')

    st.markdown('**可选：仅在每条序列的固定范围内搜索（0 为序列起始）**')
    col1, col2 = st.columns(2)
    with col1:
        search_start = st.number_input('搜索起始位置 (start)', min_value=0, value=0, step=1)
    with col2:
        search_end = st.number_input('搜索结束位置 (end, 不含)', min_value=0, value=0, step=1)

    query_btn = st.button('🔍 查询序列')
    query_log_box = st.empty()

    if query_btn:
        if not q_data_path or not os.path.exists(q_data_path):
            st.error('路径不存在或未填写')
        elif not samples_sel:
            st.error('请先加载并选择至少一个样本')
        elif not barcode_sel:
            st.error('请先选择一个barcode编号')
        elif not sequences:
            st.error('请填写要查询的序列')
        else:
            seq_list = [s.strip().upper() for s in sequences.splitlines() if s.strip()]
            sample_list = samples_sel
            barcode_list = [str(b) for b in barcode_sel]

            logs2 = ''
            try:
                # 传入 search_range tuple (start, end) 或 None
                srange = (int(search_start), int(search_end)) if (search_end and search_end > 0) else None
                for update in search_sequences_in_results(q_data_path, seq_list, sample_list, barcode_list, progress=None, search_range=srange):
                    logs2 += update + "\n"
                    log(update)
                    query_log_box.text_area('查询日志', value=logs2[-20000:], height=400)

                # 查询完成后，尝试加载最近一次结构化的 JSON 结果并展示为表格
                seq_search_dir = os.path.join(q_data_path, "03.Analysis_Results", "sequence_searches")
                if os.path.exists(seq_search_dir):
                    json_files = [os.path.join(seq_search_dir, f) for f in os.listdir(seq_search_dir) if f.endswith('.json')]
                    if json_files:
                        latest = max(json_files, key=os.path.getmtime)
                        try:
                            with open(latest, 'r') as jf:
                                jr = json.load(jf)

                            qseqs = jr.get('query_sequences', [])
                            brs = jr.get('barcode_results', {})

                            rows = []
                            for _, info in brs.items():
                                sample = info.get('sample_name')
                                barcode = info.get('barcode_name')
                                total = info.get('total_sequences', 0)
                                row = {'sample': sample, 'barcode': barcode, 'total_sequences': total}

                                # 汇总每个查询序列的丰度
                                qcounts = {}
                                for m in info.get('matches', []):
                                    qidx = m.get('query_seq_idx') or m.get('query_seq_idx')
                                    try:
                                        qidx = int(qidx)
                                    except Exception:
                                        continue
                                    qcounts[qidx] = qcounts.get(qidx, 0) + int(m.get('count', 0))

                                for idx in range(1, len(qseqs) + 1):
                                    cnt = qcounts.get(idx, 0)
                                    pct = (cnt / total) * 100 if total > 0 else 0.0
                                    row[f'Q{idx}_count'] = int(cnt)
                                    row[f'Q{idx}_pct'] = f"{pct:.2f}%"

                                rows.append(row)

                            if rows:
                                df = pd.DataFrame(rows)
                                # 按 barcode 编号排序（例如: Result_barcode12_... 按 12 排序）
                                try:
                                    df['barcode_num'] = df['barcode'].str.extract(r'barcode(\d+)', expand=False).astype(int)
                                    df = df.sort_values(['sample', 'barcode_num']).reset_index(drop=True)
                                    df = df.drop(columns=['barcode_num'])
                                except Exception:
                                    df = df.sort_values(['sample', 'barcode'])

                                # 缓存 DataFrame 到 session_state，避免切换选项导致重跑查询
                                st.session_state['last_query_df'] = df
                                st.session_state['last_query_count'] = len(qseqs)

                                st.subheader('查询统计（按样本 / Barcode）')

                                # 从缓存取数据并显示
                                cached_df = st.session_state.get('last_query_df')
                                q_count = st.session_state.get('last_query_count', 0)
                                if cached_df is None:
                                    st.warning('未能获取缓存的查询结果')
                                else:
                                    display_df = cached_df.copy()
                                    # 对每两条查询序列一组计算编辑效率：Q2/(Q1+Q2), Q4/(Q3+Q4), ...
                                    if q_count >= 2:
                                        pair_added = False
                                        for idx in range(1, q_count, 2):  # idx=1代表Q2，与Q1配对
                                            q_even = idx + 1
                                            q_odd = idx
                                            col_even = f"Q{q_even}_count"
                                            col_odd = f"Q{q_odd}_count"
                                            eff_col = f"Edit_Efficiency_Q{q_even}_over_Q{q_odd}plusQ{q_even}"
                                            if col_even in display_df.columns and col_odd in display_df.columns:
                                                def _calc(row, co=col_odd, ce=col_even):
                                                    try:
                                                        q_odd_val = int(row.get(co, 0))
                                                        q_even_val = int(row.get(ce, 0))
                                                        denom = q_odd_val + q_even_val
                                                        if denom > 0:
                                                            return f"{(q_even_val/denom)*100:.2f}%"
                                                        return 'N/A'
                                                    except Exception:
                                                        return 'N/A'
                                                display_df[eff_col] = display_df.apply(_calc, axis=1)
                                                pair_added = True
                                            else:
                                                display_df[eff_col] = 'N/A'
                                        if not pair_added:
                                            st.info('查询序列缺少成对的 Qn_count 列，编辑效率列已填充为 N/A')
                                    else:
                                        st.info('少于 2 条查询序列，未计算编辑效率')

                                    st.dataframe(display_df)
                                    csv = display_df.to_csv(index=False).encode('utf-8')
                                    st.download_button('下载 CSV', csv, file_name='query_barcode_abundance.csv', mime='text/csv')
                        except Exception as e:
                            st.warning(f"载入结构化结果失败: {e}")
            except Exception as e:
                st.error(f"查询出错: {e}")
                log(f"Error during query: {e}", level='error')
