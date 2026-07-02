# tools/evaluation.py
# PostPilot evaluation metrics — IR metrics + NLP quality scores
# Following information retrieval best practices

import math
import re
import os
import json
import sqlite3
import numpy as np
from typing import List, Dict, Optional
from datetime import datetime
from api.database import get_db

DB_FILE = "pipeline_runs.db"

def init_local_db():
    """Initialize local SQLite database for fallback storage if Supabase table is missing"""
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS pipeline_runs (
            run_id TEXT PRIMARY KEY,
            started_at TEXT,
            completed_at TEXT,
            status TEXT,
            post_quality_score REAL,
            topic_score REAL,
            metadata TEXT
        )
        """)
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"[ERROR] Failed to initialize local SQLite database: {e}")

def save_run(run_id: str, started_at: str, completed_at: str, status: str, post_quality_score: float, topic_score: float, metadata: dict):
    """Save pipeline run to Supabase with transparent fallback to SQLite"""
    # 1. Attempt to write to Supabase
    try:
        db = get_db()
        data = {
            "run_id": run_id,
            "started_at": started_at,
            "completed_at": completed_at,
            "status": status,
            "post_quality_score": float(post_quality_score),
            "topic_score": float(topic_score),
            "metadata": metadata
        }
        db.table('pipeline_runs').insert(data).execute()
        print(f"[INFO] Successfully saved run {run_id} to Supabase")
        return
    except Exception as e:
        print(f"[WARN] Failed to write run to Supabase pipeline_runs: {e}. Falling back to SQLite.")

    # 2. SQLite Fallback
    try:
        init_local_db()
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT OR REPLACE INTO pipeline_runs (run_id, started_at, completed_at, status, post_quality_score, topic_score, metadata) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (run_id, started_at, completed_at, status, float(post_quality_score), float(topic_score), json.dumps(metadata))
        )
        conn.commit()
        conn.close()
        print(f"[INFO] Successfully saved run {run_id} to local SQLite database ({DB_FILE})")
    except Exception as sqle:
        print(f"[ERROR] Failed to write run to SQLite: {sqle}")

def get_latest_run() -> Optional[Dict]:
    """Retrieve the latest completed run from Supabase or local SQLite fallback"""
    # 1. Attempt to read from Supabase
    try:
        db = get_db()
        latest_run = db.table('pipeline_runs')\
            .select('*')\
            .eq('status', 'completed')\
            .order('completed_at', desc=True)\
            .limit(1)\
            .execute()
        if latest_run.data:
            return latest_run.data[0]
    except Exception as e:
        print(f"[WARN] Failed to query latest run from Supabase: {e}. Falling back to SQLite.")

    # 2. SQLite Fallback
    try:
        init_local_db()
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM pipeline_runs WHERE status = 'completed' ORDER BY completed_at DESC LIMIT 1"
        )
        row = cursor.fetchone()
        conn.close()
        if row:
            res = dict(row)
            res['metadata'] = json.loads(res['metadata']) if res.get('metadata') else {}
            return res
    except Exception as sqle:
        print(f"[ERROR] Failed to read latest run from SQLite: {sqle}")
    return None

def get_trends(limit: int = 14) -> List[Dict]:
    """Retrieve recent completed runs from Supabase or local SQLite fallback"""
    # 1. Attempt to read from Supabase
    try:
        db = get_db()
        runs = db.table('pipeline_runs')\
            .select('run_id, started_at, post_quality_score, topic_score, metadata')\
            .eq('status', 'completed')\
            .order('started_at', desc=True)\
            .limit(limit)\
            .execute()
        if runs.data:
            return runs.data
    except Exception as e:
        print(f"[WARN] Failed to query trends from Supabase: {e}. Falling back to SQLite.")

    # 2. SQLite Fallback
    try:
        init_local_db()
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(
            "SELECT run_id, started_at, post_quality_score, topic_score, metadata FROM pipeline_runs WHERE status = 'completed' ORDER BY started_at DESC LIMIT ?",
            (limit,)
        )
        rows = cursor.fetchall()
        conn.close()
        res_list = []
        for row in rows:
            res = dict(row)
            res['metadata'] = json.loads(res['metadata']) if res.get('metadata') else {}
            res_list.append(res)
        return res_list
    except Exception as sqle:
        print(f"[ERROR] Failed to read trends from SQLite: {sqle}")
    return []


class FilterAgentEvaluator:
    """
    Evaluates the filter agent using Information Retrieval metrics.

    The filter agent is fundamentally a RANKING problem:
    - Input: 50+ candidate stories
    - Output: ranked list of stories
    - Goal: best story should be ranked #1

    We measure this with:
    - Precision@K: of top K results, how many are actually relevant?
    - NDCG@K: normalized discounted cumulative gain — rewards ranking better stories higher
    - MRR: mean reciprocal rank — how early does the best story appear?
    - Recall@K: of all relevant stories, how many appear in top K?
    """

    @staticmethod
    def precision_at_k(
        ranked_stories: List[Dict],
        k: int = 5,
        relevance_threshold: int = 70
    ) -> float:
        """
        Precision@K: What fraction of top-K stories are relevant?

        A story is "relevant" if its score >= relevance_threshold.
        """
        if not ranked_stories:
            return 0.0

        top_k = ranked_stories[:k]
        relevant_count = sum(
            1 for story in top_k
            if story.get('score', 0) >= relevance_threshold
        )
        return round(relevant_count / min(k, len(top_k)), 4)

    @staticmethod
    def ndcg_at_k(
        ranked_stories: List[Dict],
        k: int = 5
    ) -> float:
        """
        NDCG@K: Normalized Discounted Cumulative Gain.

        Rewards ranking better stories higher. A story ranked #1 contributes
        more than the same story ranked #5.
        """
        if not ranked_stories:
            return 0.0

        top_k = ranked_stories[:k]
        scores = [s.get('score', 0) / 100.0 for s in top_k]

        # DCG: actual ranking
        dcg = sum(
            score / math.log2(i + 2)
            for i, score in enumerate(scores)
        )

        # Ideal DCG: if sorted by score (best possible ranking)
        ideal_scores = sorted(scores, reverse=True)
        idcg = sum(
            score / math.log2(i + 2)
            for i, score in enumerate(ideal_scores)
        )

        if idcg == 0:
            return 0.0

        return round(dcg / idcg, 4)

    @staticmethod
    def mean_reciprocal_rank(
        ranked_stories: List[Dict],
        relevance_threshold: int = 80
    ) -> float:
        """
        MRR: Mean Reciprocal Rank.

        1 / rank_of_first_relevant_result
        """
        for i, story in enumerate(ranked_stories):
            if story.get('score', 0) >= relevance_threshold:
                return round(1.0 / (i + 1), 4)
        return 0.0

    @staticmethod
    def recall_at_k(
        ranked_stories: List[Dict],
        all_stories: List[Dict],
        k: int = 5,
        relevance_threshold: int = 70
    ) -> float:
        """
        Recall@K: Of all relevant stories, what fraction appears in top K?
        """
        total_relevant = sum(
            1 for s in all_stories
            if s.get('score', 0) >= relevance_threshold
        )

        if total_relevant == 0:
            return 1.0  # No relevant stories to find

        found_in_top_k = sum(
            1 for s in ranked_stories[:k]
            if s.get('score', 0) >= relevance_threshold
        )

        return round(found_in_top_k / total_relevant, 4)

    @classmethod
    def evaluate_full(
        cls,
        ranked_stories: List[Dict],
        all_stories: List[Dict] = None,
        k: int = 5
    ) -> Dict:
        """
        Run all IR metrics and return comprehensive evaluation report.
        """
        p_at_k = cls.precision_at_k(ranked_stories, k=k)
        ndcg = cls.ndcg_at_k(ranked_stories, k=k)
        mrr = cls.mean_reciprocal_rank(ranked_stories)
        recall = cls.recall_at_k(ranked_stories, all_stories or ranked_stories, k=k)

        # Overall filter quality score (weighted average)
        overall = round(
            (p_at_k * 0.30) +
            (ndcg * 0.35) +
            (mrr * 0.25) +
            (recall * 0.10),
            4
        )

        # Grade
        if overall >= 0.85:
            grade = "A"
            interpretation = "Excellent filtering — top stories are highly relevant"
        elif overall >= 0.70:
            grade = "B"
            interpretation = "Good filtering — most top stories are relevant"
        elif overall >= 0.55:
            grade = "C"
            interpretation = "Average filtering — some irrelevant stories slipping through"
        else:
            grade = "D"
            interpretation = "Poor filtering — prompt needs improvement"

        return {
            "precision_at_k": p_at_k,
            "ndcg_at_k": ndcg,
            "mrr": mrr,
            "recall_at_k": recall,
            "overall_score": overall,
            "grade": grade,
            "interpretation": interpretation,
            "k": k,
            "stories_evaluated": len(ranked_stories),
            "timestamp": datetime.utcnow().isoformat()
        }


class WriterAgentEvaluator:
    """
    Evaluates writer agent output using NLP quality metrics.
    """

    @staticmethod
    def flesch_reading_ease(text: str) -> float:
        """
        Flesch Reading Ease score.
        Formula: 206.835 - 1.015*(words/sentences) - 84.6*(syllables/words)
        """
        try:
            import textstat
            return round(textstat.flesch_reading_ease(text), 2)
        except ImportError:
            # Manual calculation if textstat not installed
            words = text.split()
            sentences = len(re.findall(r'[.!?]+', text)) or 1
            # Rough syllable count
            syllables = sum(
                max(1, len(re.findall(r'[aeiouAEIOU]', word)))
                for word in words
            )
            if not words:
                return 0.0
            score = 206.835 - 1.015 * (len(words) / sentences) - 84.6 * (syllables / len(words))
            return round(max(0, min(100, score)), 2)

    @staticmethod
    def lexical_diversity(text: str) -> float:
        """
        Type-Token Ratio: unique_words / total_words
        """
        words = re.findall(r'\b[a-zA-Z]+\b', text.lower())
        if not words:
            return 0.0
        return round(len(set(words)) / len(words), 4)

    @staticmethod
    def factual_density(text: str) -> Dict:
        """
        Count specific claims, numbers, and named entities.
        """
        # Numbers and percentages
        numbers = re.findall(r'\b\d+\.?\d*[%x]?\b', text)
        meaningful_numbers = [n for n in numbers if len(n) > 1 or '%' in n]

        # Technical terms (proxy for named entities)
        tech_terms = re.findall(
            r'\b(LLM|RAG|API|GPU|CPU|AI|ML|NLP|GPT|LLaMA|Groq|'
            r'LangGraph|transformer|benchmark|dataset|model|agent|'
            r'pipeline|inference|embedding|vector|token)\b',
            text, re.IGNORECASE
        )

        # Arrow points (structured claims)
        arrow_points = len(re.findall(r'→', text))

        density_score = min(100, (
            len(meaningful_numbers) * 15 +
            len(set(tech_terms)) * 5 +
            arrow_points * 10
        ))

        return {
            "numbers_count": len(meaningful_numbers),
            "tech_terms_count": len(set(tech_terms)),
            "structured_points": arrow_points,
            "density_score": density_score
        }

    @staticmethod
    def structural_completeness(post_text: str) -> Dict:
        """
        Check if post has all required LinkedIn post sections.
        """
        checks = {
            "has_hook": bool(post_text.strip()) and len(post_text.split('\n')[0].split()) <= 12,
            "has_arrow_list": '→' in post_text,
            "has_impact_section": any(w in post_text.lower() for w in ['matters', 'because', 'means']),
            "has_personal_take": any(w in post_text.lower() for w in ['i ', "i've", 'my ', 'building', 'built']),
            "has_question": '?' in post_text,
            "has_hashtags": bool(re.findall(r'#\w+', post_text)),
            "correct_length": 140 <= len(post_text.split()) <= 220,
            "no_banned_words": not any(w in post_text.lower() for w in ['excited', 'thrilled', 'leverage', 'synergy'])
        }

        score = sum(checks.values()) / len(checks) * 100
        return {
            "checks": checks,
            "completeness_score": round(score, 1),
            "passed": sum(checks.values()),
            "total": len(checks)
        }

    @classmethod
    def evaluate_full(cls, post_text: str, source_text: str = "") -> Dict:
        """
        Complete writer evaluation with all NLP metrics.
        """
        readability = cls.flesch_reading_ease(post_text)
        diversity = cls.lexical_diversity(post_text)
        density = cls.factual_density(post_text)
        structure = cls.structural_completeness(post_text)
        word_count = len(post_text.split())

        # Ideal LinkedIn readability is 60-70
        readability_score = max(0, min(100, 100 - abs(readability - 65) * 2))

        # Weighted final score
        final_score = round(
            structure['completeness_score'] * 0.40 +
            readability_score * 0.20 +
            diversity * 100 * 0.15 +
            density['density_score'] * 0.25,
            1
        )

        # Engagement prediction based on research
        engagement_factors = []
        if structure['checks']['has_hook']:
            engagement_factors.append("Strong hook increases open rate by ~40%")
        if structure['checks']['has_question']:
            engagement_factors.append("Question drives 2x more comments")
        if density['numbers_count'] >= 2:
            engagement_factors.append("Specific numbers increase credibility")
        if word_count <= 220:
            engagement_factors.append("Optimal length for LinkedIn algorithm")

        return {
            "final_score": final_score,
            "readability": {
                "flesch_score": readability,
                "interpretation": "Easy" if readability > 70 else "Standard" if readability > 50 else "Difficult",
                "ideal_range": "60-70 for LinkedIn"
            },
            "lexical_diversity": diversity,
            "factual_density": density,
            "structural_completeness": structure,
            "word_count": word_count,
            "engagement_prediction": {
                "score": len(engagement_factors) * 25,
                "factors": engagement_factors
            },
            "timestamp": datetime.utcnow().isoformat()
        }


class ResearchAgentEvaluator:
    """
    Evaluates research agent coverage and source quality.
    """

    TRUSTED_DOMAINS = {
        "arxiv.org": 10, "openai.com": 10, "anthropic.com": 10,
        "deepmind.google": 10, "huggingface.co": 9,
        "github.com": 8, "techcrunch.com": 7,
        "venturebeat.com": 7, "theverge.com": 6
    }

    @classmethod
    def evaluate_full(cls, findings: List[Dict]) -> Dict:
        """Evaluate research agent output quality"""

        if not findings:
            return {
                "total_sources": 0,
                "unique_domains": 0,
                "trusted_sources": 0,
                "trusted_source_rate": 0.0,
                "avg_source_quality": 0.0,
                "max_source_quality": 0,
                "source_diversity_score": 0.0,
                "coverage_grade": "D",
                "timestamp": datetime.utcnow().isoformat()
            }

        # Source quality
        source_scores = []
        for f in findings:
            url = f.get('url', '')
            score = 3  # Default unknown source
            for domain, domain_score in cls.TRUSTED_DOMAINS.items():
                if domain in url:
                    score = domain_score
                    break
            source_scores.append(score)

        # Coverage metrics
        unique_domains = len(set(
            f.get('url', '').split('/')[2] if '/' in f.get('url', '') else ''
            for f in findings
        ))

        trusted_count = sum(1 for s in source_scores if s >= 7)

        return {
            "total_sources": len(findings),
            "unique_domains": unique_domains,
            "trusted_sources": trusted_count,
            "trusted_source_rate": round(trusted_count / len(findings), 3),
            "avg_source_quality": round(sum(source_scores) / len(source_scores), 2),
            "max_source_quality": max(source_scores),
            "source_diversity_score": min(100, unique_domains * 5),
            "coverage_grade": "A" if trusted_count >= 5 else "B" if trusted_count >= 3 else "C",
            "timestamp": datetime.utcnow().isoformat()
        }


def print_evaluation_report(
    research_eval: Dict,
    filter_eval: Dict,
    writer_eval: Dict
):
    """Print a formatted evaluation report to terminal"""
    print("\n" + "="*60)
    print("POSTPILOT EVALUATION REPORT")
    print("="*60)

    print("\n[RESEARCH AGENT]")
    print(f"  Sources found:      {research_eval.get('total_sources', 0)}")
    print(f"  Trusted sources:    {research_eval.get('trusted_sources', 0)}")
    print(f"  Source quality:     {research_eval.get('avg_source_quality', 0):.1f}/10")
    print(f"  Coverage grade:     {research_eval.get('coverage_grade', 'N/A')}")

    print("\n[FILTER AGENT] (IR Metrics)")
    print(f"  Precision@K:        {filter_eval.get('precision_at_k', 0):.3f}")
    print(f"  NDCG@K:             {filter_eval.get('ndcg_at_k', 0):.3f}")
    print(f"  MRR:                {filter_eval.get('mrr', 0):.3f}")
    print(f"  Recall@K:           {filter_eval.get('recall_at_k', 0):.3f}")
    print(f"  Overall:            {filter_eval.get('overall_score', 0):.3f}")
    print(f"  Grade:              {filter_eval.get('grade', 'N/A')}")
    print(f"  Interpretation:     {filter_eval.get('interpretation', '')}")

    print("\n[WRITER AGENT] (NLP Metrics)")
    print(f"  Final score:        {writer_eval.get('final_score', 0)}/100")
    print(f"  Readability:        {writer_eval['readability'].get('flesch_score', 0):.1f} ({writer_eval['readability'].get('interpretation', '')})")
    print(f"  Lexical diversity:  {writer_eval.get('lexical_diversity', 0):.3f}")
    print(f"  Factual density:    {writer_eval['factual_density'].get('density_score', 0)}/100")
    print(f"  Structure score:    {writer_eval['structural_completeness'].get('completeness_score', 0):.1f}/100")
    print(f"  Word count:         {writer_eval.get('word_count', 0)}")
    print(f"  Engagement pred:    {writer_eval['engagement_prediction'].get('score', 0)}/100")

    if writer_eval['engagement_prediction'].get('factors'):
        print("\n  Engagement factors:")
        for factor in writer_eval['engagement_prediction']['factors']:
            print(f"    * {factor}")

    print("\n" + "="*60 + "\n")
