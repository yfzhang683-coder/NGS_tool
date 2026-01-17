import gradio as gr
import os
import pandas as pd
from backend import run_ngs_analysis, search_sequences_in_results
import datetime
import glob
import tempfile
import shutil

# 定义界面逻辑
# 修改签名，增加 use_flash_merge 参数
def start_processing(data_path, overwrite_existing, use_flash_merge, progress=gr.Progress()):
    print(f"[DEBUG] 开始执行 start_processing 函数")
    print(f"[DEBUG] 参数 data_path: {data_path}")
    print(f"[DEBUG] 参数 overwrite_existing: {overwrite_existing}")
    print(f"[DEBUG] 参数 use_flash_merge: {use_flash_merge}")
    
    # 1. 简单校验
    if not data_path:
        print("[DEBUG] 数据路径为空")
        return "❌ 请输入数据文件夹路径"
    if not os.path.exists(data_path):
        print(f"[DEBUG] 数据路径不存在: {data_path}")
        return f"❌ 路径不存在: {data_path}"
    
    # 检查03.Analysis_Results文件夹是否存在且非空
    output_dir = os.path.join(data_path, "03.Analysis_Results")
    if os.path.exists(output_dir) and os.listdir(output_dir):
        if not overwrite_existing:
            return "⚠️ 03.Analysis_Results文件夹已存在且非空。如需重新分析，请勾选\"重新分析\"选项。"
        else:
            # 删除现有文件夹
            import shutil
            try:
                shutil.rmtree(output_dir)
            except Exception as e:
                return f"❌ 删除现有文件夹失败: {str(e)}"
    
    # 使用固定的barcode文件路径
    barcode_path = "/assets/barcode.csv"
    if not os.path.exists(barcode_path):
        print(f"[DEBUG] Barcode文件不存在: {barcode_path}")
        project_barcode_path = os.path.join(os.path.dirname(__file__), "assets", "barcode.csv")
        if os.path.exists(project_barcode_path):
            barcode_path = project_barcode_path
            print(f"[DEBUG] 使用项目目录下的Barcode文件: {barcode_path}")
        else:
            return f"❌ 未找到Barcode文件: {barcode_path}"
    
    print(f"[DEBUG] 使用的Barcode文件路径: {barcode_path}")
    
    # 2. 调用后端逻辑
    output_log = ""
    try:
        print("[DEBUG] 开始调用 run_ngs_analysis 生成器")
        # 传入 use_flash_merge 参数
        for log_update in run_ngs_analysis(data_path, barcode_path, progress, use_flash_merge=use_flash_merge):
            print(f"[DEBUG] 接收到日志更新: {log_update}")
            output_log += log_update + "\n"
            yield output_log
    except Exception as e:
        print(f"[DEBUG] 发生异常: {e}")
        yield f"{output_log}\n\n❌ 发生未捕获的异常: {str(e)}"

def load_available_samples_and_barcodes(data_path):
    """加载可用的样本和barcode信息"""
    if not data_path or not os.path.exists(data_path):
        return [], []
    
    # 查找样本目录
    root_path = os.path.join(data_path, "03.Analysis_Results")
    if not os.path.exists(root_path):
        return [], []
    
    samples = []
    barcodes = set()
    
    for sample_dir in os.listdir(root_path):
        # 过滤掉sequence_searches目录，这不是实际的测序结果
        if sample_dir == "sequence_searches":
            continue
            
        sample_path = os.path.join(root_path, sample_dir)
        if os.path.isdir(sample_path):
            samples.append(sample_dir)
            
            # 查找该样本下的barcode目录
            for item in os.listdir(sample_path):
                if item.startswith("Result_barcode") and os.path.isdir(os.path.join(sample_path, item)):
                    # 提取barcode编号
                    parts = item.split("_")
                    if len(parts) >= 3 and parts[1].startswith("barcode"):
                        barcode_num = parts[1].replace("barcode", "")
                        barcodes.add(barcode_num)
    
    return sorted(samples), sorted(list(barcodes), key=lambda x: int(x) if x.isdigit() else x)

def search_sequences(data_path, selected_samples, selected_barcodes, sequences_text, progress=gr.Progress()):
    print(f"[DEBUG] 开始执行 search_sequences 函数")
    
    # 1. 简单校验
    if not data_path:
        return "❌ 请输入数据文件夹路径"
    if not os.path.exists(data_path):
        return f"❌ 路径不存在: {data_path}"
    if not selected_samples:
        return "❌ 请选择至少一个样本"
    if not selected_barcodes:
        return "❌ 请选择一个barcode"
    if not sequences_text:
        return "❌ 请输入要查询的序列"
    
    sequences = [seq.strip().upper() for seq in sequences_text.split('\n') if seq.strip()]
    
    for i, seq in enumerate(sequences):
        if len(seq) < 20:
            return f"❌ 第{i+1}条序列长度不足20nt: {seq}"
    
    output_log = ""
    try:
        print("[DEBUG] 开始调用 search_sequences_in_results 生成器")
        log_entries = []
        for log_update in search_sequences_in_results(data_path, sequences, selected_samples, [selected_barcodes] if selected_barcodes else [], progress):
            print(f"[DEBUG] 接收到日志更新: {log_update}")
            output_log += log_update + "\n"
            log_entries.append(log_update)
        
        # 保存日志到带时间戳的文件，按照新规则命名："时间戳+选择样本+选择Barcode编号+查询序列"
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        search_results_dir = os.path.join(data_path, "03.Analysis_Results", "sequence_searches")
        os.makedirs(search_results_dir, exist_ok=True)
        
        # 生成文件名：时间戳+第一个样本名+barcode编号+第一个查询序列
        sample_name = selected_samples[0] if selected_samples else "sample"
        barcode_name = selected_barcodes
        sequence_part = sequences[0][:20] if sequences else "seq"  # 取序列前20个字符
        
        # 生成唯一的文件名
        index = 1
        log_file_path = os.path.join(search_results_dir, f"{timestamp}_{sample_name}_barcode{barcode_name}_{sequence_part}.md")
        while os.path.exists(log_file_path):
            index += 1
            log_file_path = os.path.join(search_results_dir, f"{timestamp}_{sample_name}_barcode{barcode_name}_{sequence_part}_{index}.md")
        
        with open(log_file_path, "w", encoding="utf-8") as f:
            f.write("# 序列查询结果\n\n")
            for entry in log_entries:
                if not entry.startswith("[DEBUG]"):
                    f.write(entry + "\n")
        
        output_log += f"\n\n📝 查询结果已保存到: {log_file_path}"
        yield [output_log, update_search_result_files(data_path)]
        
    except Exception as e:
        print(f"[DEBUG] 发生异常: {e}")
        yield [f"{output_log}\n\n❌ 发生未捕获的异常: {str(e)}", []]

def update_sample_and_barcode_choices(data_path):
    """根据数据路径更新样本和barcode选项"""
    samples, barcodes = load_available_samples_and_barcodes(data_path)
    return gr.CheckboxGroup(choices=samples, value=[]), gr.Dropdown(choices=barcodes, value=None)

def update_search_result_files(data_path):
    """更新搜索结果文件列表"""
    search_results_dir = os.path.join(data_path, "03.Analysis_Results", "sequence_searches")
    if not os.path.exists(search_results_dir):
        return []
    
    md_files = glob.glob(os.path.join(search_results_dir, "*.md"))
    # 按修改时间排序，最新的在前面
    md_files.sort(key=os.path.getmtime, reverse=True)
    
    # 创建临时目录并复制文件
    temp_dir = tempfile.mkdtemp()
    temp_files = []
    for md_file in md_files[:10]:  # 只处理最近的10个文件
        filename = os.path.basename(md_file)
        temp_file_path = os.path.join(temp_dir, filename)
        shutil.copy2(md_file, temp_file_path)
        temp_files.append(temp_file_path)
    
    return temp_files

# 构建 UI
with gr.Blocks(title="NGS Auto Analysis Tool") as demo:
    gr.Markdown("""
    # 🧬 NGS 自动化分析工具 (GUI版)
    **功能**：自动拼接 Reads，根据 Barcode 拆分样本。
    **结果**：结果将自动保存在数据目录下的 `03.Analysis_Results` 中。
    """)
    
    with gr.Tab("数据分析"):
        with gr.Row():
            with gr.Column(scale=1):
                # 输入区域
                path_input = gr.Textbox(
                    label="数据包根目录路径 (Server Path)",
                    placeholder="/data/20251206_ShangHaiJiaoTongDaXue...",
                    info="请输入服务器上包含 00.mergeRawFq 的完整文件夹路径"
                )
                
                # 新增的拼接模式选择框
                flash_mode_checkbox = gr.Checkbox(
                    label="使用 Flash (Overlap) 拼接",
                    value=True,
                    info="✅ 勾选：适用于短扩增子（<300bp），通过重叠区域物理拼接。\n⬜ 不勾选：适用于长扩增子（>600bp）或无重叠片段，直接首尾逻辑连接。"
                )
                
                overwrite_checkbox = gr.Checkbox(
                    label="重新分析（删除已有结果）",
                    value=False,
                    info="如果03.Analysis_Results文件夹已存在且非空，勾选此项以删除并重新分析"
                )
                
                run_btn = gr.Button("🚀 开始分析", variant="primary", size="lg")
            
            with gr.Column(scale=2):
                # 输出日志区域
                logs_output = gr.Textbox(
                    label="运行日志 (Real-time Logs)",
                    lines=20,
                    max_lines=25,
                    autoscroll=True
                )
    
    with gr.Tab("序列查询"):
        with gr.Row():
            with gr.Column(scale=1):
                # 输入区域
                query_path_input = gr.Textbox(
                    label="数据包根目录路径 (Server Path)",
                    placeholder="/data/20251206_ShangHaiJiaoTongDaXue...",
                    info="请输入服务器上包含 03.Analysis_Results 的完整文件夹路径"
                )
                
                # 样本和barcode选择
                with gr.Accordion("选择样本和Barcode", open=True):
                    query_sample_choices = gr.CheckboxGroup(
                        label="选择样本",
                        choices=[],
                        value=[]
                    )
                    
                    # 将barcode选择改为下拉菜单
                    query_barcode_choices = gr.Dropdown(
                        label="选择Barcode编号",
                        choices=[],
                        value=None,
                        multiselect=False
                    )
                    
                    # 更新按钮
                    update_choices_btn = gr.Button("🔄 更新样本和Barcode列表")
                
                query_sequences = gr.TextArea(
                    label="查询序列 (每行一条，至少20nt)",
                    placeholder="输入要查询的序列，每行一条...\n例如:\nATCGATCGATCGATCGATCGATCG\nGCTAGCTAGCTAGCTAGCTAGCTA",
                    lines=10
                )
                
                query_btn = gr.Button("🔍 查询序列", variant="primary", size="lg")
            
            with gr.Column(scale=2):
                # 输出结果区域
                query_output = gr.Textbox(
                    label="查询结果",
                    lines=20,
                    max_lines=25,
                    autoscroll=True
                )
                
                # 添加文件列表组件
                query_result_files = gr.File(
                    label="历史查询结果文件",
                    file_count="multiple"
                )
                
                # 添加刷新按钮
                refresh_files_btn = gr.Button("🔄 刷新文件列表")

    # 绑定事件
    run_btn.click(
        fn=start_processing,
        # 这里对应 start_processing 的参数顺序
        inputs=[path_input, overwrite_checkbox, flash_mode_checkbox],
        outputs=logs_output
    )
    
    update_choices_btn.click(
        fn=update_sample_and_barcode_choices,
        inputs=[query_path_input],
        outputs=[query_sample_choices, query_barcode_choices]
    )
    
    def wrapped_search_sequences(*args):
        # 将生成器包装成适合Gradio使用的格式
        gen = search_sequences(*args)
        for output in gen:
            if isinstance(output, list):
                yield output
            else:
                yield [output, []]
    
    query_btn.click(
        fn=wrapped_search_sequences,
        inputs=[query_path_input, query_sample_choices, query_barcode_choices, query_sequences],
        outputs=[query_output, query_result_files]
    )
    
    refresh_files_btn.click(
        fn=update_search_result_files,
        inputs=[query_path_input],
        outputs=[query_result_files]
    )

if __name__ == "__main__":
    # 允许局域网访问 (0.0.0.0)，指定端口 7850 (避免常用端口冲突)
    print("启动 GUI 服务: http://localhost:7850")
    # 添加allowed_paths参数以允许访问外部文件
    demo.queue().launch(
        server_name="0.0.0.0", 
        server_port=7850,
        allowed_paths=["/"]
    )
