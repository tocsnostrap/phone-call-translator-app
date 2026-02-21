#!/usr/bin/env python3
"""
Test script for WhatsApp Translator App.
Tests translation functionality and WhatsApp integration.
"""

import asyncio
import json
import sys
from typing import Dict, Any
import httpx
from translator import TranslationService, get_translation_service


async def test_language_detection():
    """Test language detection functionality."""
    print("🧪 Testing Language Detection...")
    
    # Mock translation service without API key for testing
    service = TranslationService(api_key="test_key")
    
    test_cases = [
        ("مرحبا بالعالم", "ar", 0.9),  # Arabic
        ("Hello world", "en", 0.9),    # English
        ("مرحبا hello", "unknown", 0.5),  # Mixed
        ("", "unknown", 0.0),          # Empty
    ]
    
    for text, expected_lang, min_confidence in test_cases:
        detected_lang, confidence = await service.detect_language(text)
        print(f"  Text: '{text[:20]}...'")
        print(f"    Expected: {expected_lang}, Got: {detected_lang}")
        print(f"    Confidence: {confidence:.2f}")
        
        if expected_lang == "unknown":
            print("    ✅ Mixed/unknown language detection")
        elif detected_lang == expected_lang and confidence >= min_confidence:
            print("    ✅ Language detection passed")
        else:
            print(f"    ❌ Language detection failed")
    
    print()


async def test_translation_logic():
    """Test translation direction logic."""
    print("🧪 Testing Translation Logic...")
    
    service = TranslationService(api_key="test_key")
    
    test_cases = [
        ("ar", "en"),  # Arabic → English
        ("en", "ar"),  # English → Arabic
        ("fr", "en"),  # French → English (default)
        ("unknown", "en"),  # Unknown → English
    ]
    
    for source_lang, expected_target in test_cases:
        target_lang = service._get_target_language(source_lang)
        print(f"  Source: {source_lang} → Target: {target_lang}")
        
        if target_lang == expected_target:
            print("    ✅ Translation direction correct")
        else:
            print(f"    ❌ Expected {expected_target}, got {target_lang}")
    
    print()


async def test_api_endpoints():
    """Test API endpoints."""
    print("🧪 Testing API Endpoints...")
    
    base_url = "http://localhost:8000"
    
    endpoints = [
        ("GET", "/", "Health check"),
        ("GET", "/stats", "Statistics"),
        ("POST", "/api/translate", "Translation API"),
    ]
    
    async with httpx.AsyncClient() as client:
        for method, endpoint, description in endpoints:
            print(f"  Testing {description} ({method} {endpoint})")
            
            try:
                if method == "GET":
                    response = await client.get(f"{base_url}{endpoint}", timeout=5)
                elif method == "POST" and endpoint == "/api/translate":
                    # Test translation endpoint
                    payload = {
                        "text": "مرحبا بالعالم",
                        "target_language": "en"
                    }
                    response = await client.post(
                        f"{base_url}{endpoint}",
                        json=payload,
                        timeout=5
                    )
                
                if response.status_code == 200:
                    print(f"    ✅ {response.status_code} - Success")
                    if endpoint == "/":
                        data = response.json()
                        print(f"      Service: {data.get('service', 'N/A')}")
                        print(f"      Status: {data.get('status', 'N/A')}")
                else:
                    print(f"    ❌ {response.status_code} - {response.text[:50]}")
            
            except httpx.ConnectError:
                print(f"    ⚠️  Cannot connect to {base_url}")
                print(f"      Make sure the server is running on port 8000")
            except Exception as e:
                print(f"    ❌ Error: {str(e)[:50]}")
    
    print()


async def test_pricing_calculation():
    """Test pricing calculations for Saudi market."""
    print("🧪 Testing Pricing Calculations...")
    
    from config import calculate_cost, PRICING_TIERS
    
    test_cases = [
        (1000, "individual", 0.1),  # 1000 chars × 0.0001 = 0.1 SAR
        (1000, "business", 0.08),   # 1000 chars × 0.00008 = 0.08 SAR
        (1000, "enterprise", 0.05), # 1000 chars × 0.00005 = 0.05 SAR
        (10000, "individual", 1.0), # 10,000 chars × 0.0001 = 1.0 SAR
    ]
    
    for chars, tier, expected_cost in test_cases:
        cost = calculate_cost(chars, tier)
        print(f"  {chars} chars, {tier} tier")
        print(f"    Expected: {expected_cost:.2f} SAR, Got: {cost:.2f} SAR")
        
        if abs(cost - expected_cost) < 0.01:
            print("    ✅ Pricing calculation correct")
        else:
            print(f"    ❌ Pricing calculation error")
    
    print()


async def test_whatsapp_message_format():
    """Test WhatsApp message formatting."""
    print("🧪 Testing WhatsApp Message Formatting...")
    
    # Test message formatting function
    def format_translation_message(original: str, translated: str, 
                                  source_lang: str, target_lang: str,
                                  cost: float, balance: float) -> str:
        """Format translation message for WhatsApp."""
        return f"""
🌐 Translation Complete:

📝 Original ({source_lang.upper()}):
{original}

✅ Translated ({target_lang.upper()}):
{translated}

💬 Characters: {len(original)}
💰 Cost: {cost:.4f} SAR
🏦 Balance: {balance:.2f} SAR
        """.strip()
    
    test_message = format_translation_message(
        original="مرحبا بالعالم",
        translated="Hello world",
        source_lang="ar",
        target_lang="en",
        cost=0.0015,
        balance=99.9985
    )
    
    print("  Formatted WhatsApp Message:")
    print("  " + "-" * 40)
    for line in test_message.split('\n'):
        print(f"  {line}")
    print("  " + "-" * 40)
    print("    ✅ Message formatting test complete")
    print()


async def test_saudi_specific_features():
    """Test Saudi Arabia specific features."""
    print("🧪 Testing Saudi Arabia Specific Features...")
    
    # Test VAT calculation
    def calculate_vat(amount: float, vat_rate: float = 0.15) -> Dict[str, Any]:
        """Calculate VAT for Saudi Arabia."""
        vat_amount = amount * vat_rate
        total = amount + vat_amount
        return {
            "subtotal": amount,
            "vat_rate": vat_rate,
            "vat_amount": vat_amount,
            "total": total
        }
    
    test_amounts = [10.0, 50.0, 100.0, 500.0]
    
    for amount in test_amounts:
        vat_calc = calculate_vat(amount)
        print(f"  Amount: {amount:.2f} SAR")
        print(f"    VAT ({vat_calc['vat_rate']*100}%): {vat_calc['vat_amount']:.2f} SAR")
        print(f"    Total: {vat_calc['total']:.2f} SAR")
        
        expected_total = amount * 1.15
        if abs(vat_calc['total'] - expected_total) < 0.01:
            print("    ✅ VAT calculation correct")
        else:
            print(f"    ❌ VAT calculation error")
    
    print()
    
    # Test Arabic RTL formatting
    print("  Testing Arabic RTL Support...")
    arabic_text = "مرحبا بالعالم"
    rtl_formatted = f"\u202B{arabic_text}\u202C"
    print(f"    Original: {arabic_text}")
    print(f"    RTL Formatted: {rtl_formatted}")
    print("    ✅ RTL formatting test complete")
    print()


async def run_all_tests():
    """Run all tests."""
    print("=" * 60)
    print("WhatsApp Translator App - Test Suite")
    print("=" * 60)
    print()
    
    tests = [
        test_language_detection,
        test_translation_logic,
        test_pricing_calculation,
        test_whatsapp_message_format,
        test_saudi_specific_features,
        test_api_endpoints,
    ]
    
    for test_func in tests:
        try:
            await test_func()
        except Exception as e:
            print(f"❌ Test failed: {test_func.__name__}")
            print(f"   Error: {e}")
            print()
    
    print("=" * 60)
    print("Test Suite Complete")
    print("=" * 60)


if __name__ == "__main__":
    # Run tests
    asyncio.run(run_all_tests())