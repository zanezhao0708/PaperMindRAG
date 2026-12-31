"""BM25 稀疏检索模块：纯 NumPy/标准库实现，零新增依赖。

BM25 是经典词频-逆文档频率打分：
    score(q, d) = Σ IDF(qi) * tf·(k1+1) / (tf + k1·(1-b+b·|d|/avgdl))
专业术语（PatchCore/MVTec/coreset）词面精确匹配是稠密向量的弱项，
BM25 恰好补上；两者用 RRF 融合（见 retriever.py）。

中文支持：不引分词库，CJK 连续段切字符 bigram（"异常检测"->异常/常检/检测），
词面召回足够且完全可解释。
"""
import heapq
import math
import re
from collections import Counter
from typing import Dict, List, Tuple

_WORD = re.compile(r"[a-zA-Z0-9]+")
_CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")


def tokenize(text: str) -> List[str]:
    """英文小写化 + CJK 字符 bigram。"""
    tokens = [w.lower() for w in _WORD.findall(text)]
    for run in _CJK_RUN.findall(text):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i:i + 2] for i in range(len(run) - 1))
    return tokens


class BM25Index:
    """针对小规模语料（万级块）的内存 BM25 索引。"""

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self._postings: Dict[str, List[Tuple[int, int]]] = {}
        self._doc_len: List[int] = []
        self._avgdl = 0.0

    def build(self, texts: List[str]) -> "BM25Index":
        postings = {}
        lengths = []
        for i, text in enumerate(texts):
            tokens = tokenize(text)
            lengths.append(len(tokens))
            for term, tf in Counter(tokens).items():
                postings.setdefault(term, []).append((i, tf))
        self._postings = postings
        self._doc_len = lengths
        self._avgdl = sum(lengths) / len(lengths) if lengths else 0.0
        return self

    def search(self, query: str, top_k: int = 10) -> List[Tuple[int, float]]:
        """只访问命中词的倒排列表，同分时按原文档顺序返回。"""
        if top_k <= 0 or not self._postings:
            return []
        scores = {}
        for term in tokenize(query):
            matches = self._postings.get(term)
            if not matches:
                continue
            df = len(matches)
            idf = math.log(1 + (len(self._doc_len) - df + 0.5) / (df + 0.5))
            for i, tf in matches:
                denom = tf + self.k1 * (1 - self.b + self.b * self._doc_len[i] / self._avgdl)
                scores[i] = scores.get(i, 0.0) + idf * tf * (self.k1 + 1) / denom
        return heapq.nsmallest(top_k, scores.items(), key=lambda hit: (-hit[1], hit[0]))
