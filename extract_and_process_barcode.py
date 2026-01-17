#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
处理3'端barcode序列的脚本
功能：在找到3'端barcode序列文件后，只保留该序列的前50bp，
然后将这50bp作为3'barcode文件进行反向互补、与5'barcode合并等后续处理
"""

import os
import sys
import argparse
from Bio import SeqIO, Seq
from Bio.Seq import Seq
from Bio.SeqRecord import SeqRecord


def reverse_complement(sequence):
    """
    计算DNA序列的反向互补序列
    """
    complement_map = {'A': 'T', 'T': 'A', 'C': 'G', 'G': 'C', 'N': 'N'}
    complement_seq = ''.join([complement_map[base] for base in sequence.upper()])
    return complement_seq[::-1]  # 反向


def extract_first_50bp(input_file, output_file):
    """
    从输入文件中提取每条序列的前50bp并保存到输出文件
    """
    extracted_sequences = []
    
    for record in SeqIO.parse(input_file, "fasta"):
        # 只保留前50bp
        if len(record.seq) > 50:
            new_seq = record.seq[:50]
            new_record = SeqRecord(
                new_seq,
                id=record.id + "_50bp",
                description=record.description + " (first 50bp)"
            )
        else:
            # 如果序列长度不足50bp，则保留完整序列
            new_record = SeqRecord(
                record.seq,
                id=record.id + "_full",
                description=record.description + " (full sequence)"
            )
        
        extracted_sequences.append(new_record)
    
    with open(output_file, 'w') as output:
        SeqIO.write(extracted_sequences, output, "fasta")
    
    print(f"已将 {input_file} 中的序列截取前50bp并保存到 {output_file}")


def process_3prime_barcode_with_5prime(sequences_3prime_file, five_prime_barcode, output_file):
    """
    将3'端barcode（已截取前50bp）与5'端barcode合并
    """
    combined_sequences = []
    
    for record in SeqIO.parse(sequences_3prime_file, "fasta"):
        # 获取3'端barcode的反向互补序列
        reversed_seq = reverse_complement(str(record.seq))
        
        # 与5'端barcode合并
        combined_seq = five_prime_barcode + reversed_seq
        
        new_record = SeqRecord(
            combined_seq,
            id=record.id + "_with_5prime",
            description=record.description + f" (combined with 5' barcode: {five_prime_barcode})"
        )
        
        combined_sequences.append(new_record)
    
    with open(output_file, 'w') as output:
        SeqIO.write(combined_sequences, output, "fasta")
    
    print(f"已将 {sequences_3prime_file} 中的3'端序列与5'端barcode反向互补后合并，保存到 {output_file}")


def main():
    parser = argparse.ArgumentParser(description='处理3\'端barcode序列，截取前50bp后与5\'端barcode合并')
    parser.add_argument('input_file', help='输入的序列文件路径')
    parser.add_argument('five_prime_barcode', help='5\'端barcode序列')
    parser.add_argument('-o', '--output', required=True, help='输出文件路径')
    parser.add_argument('--temp', help='临时文件路径（可选，默认在输出目录下创建）')
    
    args = parser.parse_args()
    
    # 如果没有指定临时文件路径，则在输出目录下创建
    if not args.temp:
        temp_dir = os.path.dirname(args.output)
        temp_file = os.path.join(temp_dir, "temp_50bp_sequences.fasta")
    else:
        temp_file = args.temp
    
    try:
        # 步骤1：提取前50bp
        extract_first_50bp(args.input_file, temp_file)
        
        # 步骤2：将50bp序列反向互补并与5'端barcode合并
        process_3prime_barcode_with_5prime(temp_file, args.five_prime_barcode, args.output)
        
        # 清理临时文件
        os.remove(temp_file)
        print(f"处理完成！结果已保存到 {args.output}")
        
    except Exception as e:
        print(f"处理过程中发生错误: {e}")
        if os.path.exists(temp_file):
            os.remove(temp_file)  # 确保清理临时文件
        sys.exit(1)


if __name__ == "__main__":
    main()