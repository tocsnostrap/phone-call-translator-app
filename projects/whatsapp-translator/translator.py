"""
Translation service with Google Cloud Translation API integration.
"""

import json
import logging
from typing import Optional, Tuple, Dict, Any
import httpx
from pydantic import BaseModel
import redis
from config import settings, SUPPORTED_LANGUAGES

logger = logging.getLogger(__name__)


class TranslationResult(BaseModel):
    """Translation result model."""
    original_text: str
    translated_text: str
    source_language: str
    target_language: str
    confidence: float
    character_count: int
    cost: float


class TranslationService:
    """Google Cloud Translation service with caching."""
    
    def __init__(self, api_key: str, redis_client: Optional[redis.Redis] = None):
        self.api_key = api_key
        self.redis_client = redis_client
        self.base_url = "https://translation.googleapis.com/language/translate/v2"
        
    def _get_cache_key(self, text: str, target_lang: str, source_lang: Optional[str]) -> str:
        """Generate cache key for translation."""
        source = source_lang or "auto"
        text_hash = hash(text)
        return f"translation:{text_hash}:{target_lang}:{source}"
    
    def _get_from_cache(self, cache_key: str) -> Optional[TranslationResult]:
        """Get translation from cache."""
        if not self.redis_client:
            return None
        
        try:
            cached = self.redis_client.get(cache_key)
            if cached:
                data = json.loads(cached)
                return TranslationResult(**data)
        except Exception as e:
            logger.error(f"Cache read error: {e}")
        
        return None
    
    def _save_to_cache(self, cache_key: str, result: TranslationResult, ttl: int = 3600):
        """Save translation to cache."""
        if not self.redis_client:
            return
        
        try:
            self.redis_client.setex(cache_key, ttl, json.dumps(result.dict()))
        except Exception as e:
            logger.error(f"Cache write error: {e}")
    
    async def detect_language(self, text: str) -> Tuple[str, float]:
        """
        Detect language of text.
        Returns (language_code, confidence)
        """
        # Fast heuristic detection for Arabic/English
        arabic_chars = sum(1 for char in text if '\u0600' <= char <= '\u06FF')
        english_chars = sum(1 for char in text if 'a' <= char.lower() <= 'z')
        total_chars = len(text)
        
        if total_chars == 0:
            return "unknown", 0.0
        
        arabic_ratio = arabic_chars / total_chars
        english_ratio = english_chars / total_chars
        
        if arabic_ratio > 0.3:  # More than 30% Arabic characters
            return "ar", min(arabic_ratio, 0.95)
        elif english_ratio > 0.3:  # More than 30% English characters
            return "en", min(english_ratio, 0.95)
        
        # Fallback to Google API for mixed or other languages
        if not self.api_key:
            return "unknown", 0.5
        
        params = {
            "q": text[:100],  # Limit for detection
            "key": self.api_key
        }
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/detect",
                    params=params,
                    timeout=5
                )
                
                if response.status_code == 200:
                    data = response.json()
                    if "data" in data and "detections" in data["data"]:
                        detection = data["data"]["detections"][0][0]
                        return detection["language"], detection["confidence"]
        except Exception as e:
            logger.error(f"Google detection API error: {e}")
        
        return "unknown", 0.5
    
    def _get_target_language(self, source_lang: str) -> str:
        """Get target language based on source (Arabic ↔ English)."""
        if source_lang == "ar":
            return "en"
        elif source_lang == "en":
            return "ar"
        else:
            # Default to English for unknown languages
            return "en"
    
    async def translate(
        self,
        text: str,
        target_language: Optional[str] = None,
        source_language: Optional[str] = None,
        tier: str = "individual"
    ) -> TranslationResult:
        """
        Translate text with caching and cost calculation.
        
        Args:
            text: Text to translate
            target_language: Target language code (default: auto-detect opposite)
            source_language: Source language code (default: auto-detect)
            tier: Pricing tier (individual, business, enterprise)
        
        Returns:
            TranslationResult object
        """
        # Check cache first
        cache_key = self._get_cache_key(text, target_language or "auto", source_language)
        cached = self._get_from_cache(cache_key)
        if cached:
            logger.info(f"Cache hit for translation: {cache_key}")
            return cached
        
        # Detect source language if not provided
        if not source_language:
            source_language, confidence = await self.detect_language(text)
        else:
            confidence = 0.9
        
        # Determine target language if not provided
        if not target_language:
            target_language = self._get_target_language(source_language)
        
        # Validate languages
        if source_language not in SUPPORTED_LANGUAGES:
            logger.warning(f"Unsupported source language: {source_language}")
        
        if target_language not in SUPPORTED_LANGUAGES:
            logger.warning(f"Unsupported target language: {target_language}")
        
        # Prepare translation request
        params = {
            "q": text,
            "target": target_language,
            "key": self.api_key,
            "format": "text"
        }
        
        if source_language and source_language != "unknown":
            params["source"] = source_language
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.base_url,
                    params=params,
                    timeout=10
                )
                
                if response.status_code == 200:
                    data = response.json()
                    translated_text = data["data"]["translations"][0]["translatedText"]
                    
                    # Calculate cost
                    from config import calculate_cost
                    cost = calculate_cost(len(text), tier)
                    
                    result = TranslationResult(
                        original_text=text,
                        translated_text=translated_text,
                        source_language=source_language,
                        target_language=target_language,
                        confidence=confidence,
                        character_count=len(text),
                        cost=cost
                    )
                    
                    # Cache the result
                    self._save_to_cache(cache_key, result)
                    
                    logger.info(f"Translation completed: {source_language}→{target_language}, {len(text)} chars, ${cost:.4f}")
                    return result
                
                else:
                    error_msg = f"Translation API error: {response.status_code}"
                    logger.error(f"{error_msg} - {response.text}")
                    raise Exception(error_msg)
        
        except httpx.TimeoutException:
            error_msg = "Translation service timeout"
            logger.error(error_msg)
            raise Exception(error_msg)
        
        except Exception as e:
            logger.error(f"Translation failed: {e}")
            raise
    
    async def batch_translate(
        self,
        texts: list[str],
        target_language: str,
        source_language: Optional[str] = None,
        tier: str = "individual"
    ) -> list[TranslationResult]:
        """
        Translate multiple texts in batch.
        """
        results = []
        
        for text in texts:
            try:
                result = await self.translate(text, target_language, source_language, tier)
                results.append(result)
            except Exception as e:
                logger.error(f"Batch translation failed for text: {e}")
                # Add error result
                results.append(TranslationResult(
                    original_text=text,
                    translated_text=f"[Translation failed: {str(e)}]",
                    source_language=source_language or "unknown",
                    target_language=target_language,
                    confidence=0.0,
                    character_count=len(text),
                    cost=0.0
                ))
        
        return results
    
    def get_supported_languages(self) -> Dict[str, Any]:
        """Get list of supported languages."""
        return SUPPORTED_LANGUAGES.copy()


# Singleton instance
_translation_service: Optional[TranslationService] = None


def get_translation_service(
    api_key: Optional[str] = None,
    redis_client: Optional[redis.Redis] = None
) -> TranslationService:
    """Get or create translation service instance."""
    global _translation_service
    
    if _translation_service is None:
        api_key = api_key or settings.google_cloud_api_key
        _translation_service = TranslationService(api_key, redis_client)
    
    return _translation_service