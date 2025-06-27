#!/usr/bin/env python3
"""
Test script for Gmail thread cleaning utility
"""

from clean_threads import clean_thread, clean_threads, get_cleaning_stats
import json

def main():
    # Sample Gmail thread data (based on the actual structure from Convex)
    sample_thread = {
        "createdAt": 1750984356540,
        "data": {
            "messages": [
                {
                    "body": "",
                    "date": "Fri, 06 Jun 2025 20:43:45 +0000",
                    "from": "Aria Han <aria@divertissement.ai>",
                    "id": "19746fc3e01bc378",
                    "payload": {
                        "body": {"size": 0},
                        "filename": "",
                        "headers": [
                            {"name": "From", "value": "Aria Han <aria@divertissement.ai>"},
                            {"name": "To", "value": "Shreyash Hamal <shrey@divertissement.ai>, Espoir Byamungu <espoir@divertissement.ai>, ethan@divertissement.ai, shaun@divertissement.ai, Myat Paing <paing@divertissement.ai>"},
                            {"name": "Subject", "value": "Invitation: minecraft @ Fri Jun 13, 2025 6pm - 9pm (PDT) (Shreyash Hamal)"},
                            {"name": "Date", "value": "Fri, 06 Jun 2025 20:43:45 +0000"},
                            {"name": "Message-ID", "value": "<calendar-598778cc-fad8-4b47-8ccd-99a0c323d601@google.com>"},
                            {"name": "Content-Type", "value": 'multipart/mixed; boundary="0000000000004debb90636ed49fd"'},
                        ],
                        "mimeType": "multipart/mixed",
                        "partId": "",
                        "parts": [
                            {
                                "body": {"size": 0},
                                "filename": "",
                                "headers": [
                                    {"name": "Content-Type", "value": 'multipart/alternative; boundary="0000000000004debb80636ed49fb"'}
                                ],
                                "mimeType": "multipart/alternative",
                                "partId": "0",
                                "parts": [
                                    {
                                        "body": {
                                            "data": "bWluZWNyYWZ0DQpGcmlkYXkgSnVuIDEzLCAyMDI1IOKLhSA2cG0g4oCTIDlwbQ0KUGFjaWZpYyBUaW1lIC0gTG9zIEFuZ2VsZXMNCg0KSm9pbiB3aXRoIEdvb2dsZSBNZWV0DQpodHRwczovL21lZXQuZ29vZ2xlLmNvbS9vbnotZW1pbi16eXA_aHM9MjI0DQoNCg0KCQ0KSm9pbiBieSBwaG9uZQ0KKFVTKSArMSA5MjktMjc2LTA0NTgNClBJTjogMTYxNDU2NTc4DQoNCk1vcmUgcGhvbmUgbnVtYmVycw0KaHR0cHM6Ly90ZWwubWVldC9vbnotZW1pbi16eXA_cGluPTc3NjcxNTg1Mzc4NzYmaHM9MA0KDQoNCk9yZ2FuaXplcg0KQXJpYSBIYW4NCmFyaWFAZGl2ZXJ0aXNzZW1lbnQuYWkNCg0KR3Vlc3RzDQpBcmlhIEhhbiAtIG9yZ2FuaXplcg0KRXNwb2lyIEJ5YW11bmd1DQpldGhhbkBkaXZlcnRpc3NlbWVudC5haQ0Kc2hhdW5AZGl2ZXJ0aXNzZW1lbnQuYWkNCk15YXQgUGFpbmcNClNocmV5YXNoIEhhbWFsDQpWaWV3IGFsbCBndWVzdCBpbmZvICANCmh0dHBzOi8vY2FsZW5kYXIuZ29vZ2xlLmNvbS9jYWxlbmRhci9ldmVudD9hY3Rpb249VklFVyZlaWQ9TkhGaU9EUnNkbXR2YzNBMlpEbHRZbXRuYm1Gek5YVmlhMndnYzJoeVpYbEFaR2wyWlhKMGFYTnpaVzFsYm5RdVlXayZ0b2s9TWpJallYSnBZVUJrYVhabGNuUnBjM05sYldWdWRDNWhhVGhoWldRd1lUVXlNelV6TW1GbFpXWTVZVEJtWldFeFpEUTVaREk1Wm1JME1USXdOVEV5WXpNJmN0ej1BbWVyaWNhJTJGTG9zX0FuZ2VsZXMmaGw9ZW4mZXM9MQ0KDQpSZXBseSBmb3Igc2hyZXlAZGl2ZXJ0aXNzZW1lbnQuYWkgYW5kIHZpZXcgbW9yZSBkZXRhaWxzICANCmh0dHBzOi8vY2FsZW5kYXIuZ29vZ2xlLmNvbS9jYWxlbmRhci9ldmVudD9hY3Rpb249VklFVyZlaWQ9TkhGaU9EUnNkbXR2YzNBMlpEbHRZbXRuYm1Gek5YVmlhMndnYzJoeVpYbEFaR2wyWlhKMGFYTnpaVzFsYm5RdVlXayZ0b2s9TWpJallYSnBZVUJrYVhabGNuUnBjM05sYldWdWRDNWhhVGhoWldRd1lUVXlNelV6TW1GbFpXWTVZVEJtWldFeFpEUTVaREk1Wm1JME1USXdOVEV5WXpNJmN0ej1BbWVyaWNhJTJGTG9zX0FuZ2VsZXMmaGw9ZW4mZXM9MQ0KWW91ciBhdHRlbmRhbmNlIGlzIG9wdGlvbmFsLg0KDQp-fi8vfn4NCkludml0YXRpb24gZnJvbSBHb29nbGUgQ2FsZW5kYXI6IGh0dHBzOi8vY2FsZW5kYXIuZ29vZ2xlLmNvbS9jYWxlbmRhci8NCg0KWW91IGFyZSByZWNlaXZpbmcgdGhpcyBlbWFpbCBiZWNhdXNlIHlvdSBhcmUgc3Vic2NyaWJlZCB0byBjYWxlbmRhciAgDQpub3RpZmljYXRpb25zLiBUbyBzdG9wIHJlY2VpdmluZyB0aGVzZSBlbWFpbHMsIGdvIHRvICANCmh0dHBzOi8vY2FsZW5kYXIuZ29vZ2xlLmNvbS9jYWxlbmRhci9yL3NldHRpbmdzLCBzZWxlY3QgdGhpcyBjYWxlbmRhciwgYW5kICANCmNoYW5nZSAiT3RoZXIgbm90aWZpY2F0aW9ucyIuDQoNCkZvcndhcmRpbmcgdGhpcyBpbnZpdGF0aW9uIGNvdWxkIGFsbG93IGFueSByZWNpcGllbnQgdG8gc2VuZCBhIHJlc3BvbnNlIHRvICANCnRoZSBvcmdhbml6ZXIsIGJlIGFkZGVkIHRvIHRoZSBndWVzdCBsaXN0LCBpbnZpdGUgb3RoZXJzIHJlZ2FyZGxlc3Mgb2YgIA0KdGhlaXIgb3duIGludml0YXRpb24gc3RhdHVzLCBvciBtb2RpZnkgeW91ciBSU1ZQLg0KDQpMZWFybiBtb3JlIGh0dHBzOi8vc3VwcG9ydC5nb29nbGUuY29tL2NhbGVuZGFyL2Fuc3dlci8zNzEzNSNmb3J3YXJkaW5nDQo=-fi8vfn4NCkludml0YXRpb24gZnJvbSBHb29nbGUgQ2FsZW5kYXI6IGh0dHBzOi8vY2FsZW5kYXIuZ29vZ2xlLmNvbS9jYWxlbmRhci8NCg0KWW91IGFyZSByZWNlaXZpbmcgdGhpcyBlbWFpbCBiZWNhdXNlIHlvdSBhcmUgc3Vic2NyaWJlZCB0byBjYWxlbmRhciAgDQpub3RpZmljYXRpb25zLiBUbyBzdG9wIHJlY2VpdmluZyB0aGVzZSBlbWFpbHMsIGdvIHRvICANCmh0dHBzOi8vY2FsZW5kYXIuZ29vZ2xlLmNvbS9jYWxlbmRhci9yL3NldHRpbmdzLCBzZWxlY3QgdGhpcyBjYWxlbmRhciwgYW5kICANCmNoYW5nZSAiT3RoZXIgbm90aWZpY2F0aW9ucyIuDQoNCkZvcndhcmRpbmcgdGhpcyBpbnZpdGF0aW9uIGNvdWxkIGFsbG93IGFueSByZWNpcGllbnQgdG8gc2VuZCBhIHJlc3BvbnNlIHRvICANCnRoZSBvcmdhbml6ZXIsIGJlIGFkZGVkIHRvIHRoZSBndWVzdCBsaXN0LCBpbnZpdGUgb3RoZXJzIHJlZ2FyZGxlc3Mgb2YgIA0KdGhlaXIgb3duIGludml0YXRpb24gc3RhdHVzLCBvciBtb2RpZnkgeW91ciBSU1ZQLg0KDQpMZWFybiBtb3JlIGh0dHBzOi8vc3VwcG9ydC5nb29nbGUuY29tL2NhbGVuZGFyL2Fuc3dlci8zNzEzNSNmb3J3YXJkaW5nDQo=",
                                            "size": 1685,
                                        },
                                        "filename": "",
                                        "headers": [
                                            {"name": "Content-Type", "value": 'text/plain; charset="UTF-8"; format=flowed; delsp=yes'},
                                            {"name": "Content-Transfer-Encoding", "value": "base64"}
                                        ],
                                        "mimeType": "text/plain",
                                        "partId": "0.0",
                                    }
                                ]
                            }
                        ]
                    },
                    "snippet": "minecraft Join with Google Meet – You have been invited by Aria Han to attend an event named minecraft on Friday Jun 13, 2025 ⋅ 6pm – 9pm (Pacific Time - Los Angeles).",
                    "subject": "Invitation: minecraft @ Fri Jun 13, 2025 6pm - 9pm (PDT) (Shreyash Hamal)",
                    "threadId": "19746fc3e01bc378",
                    "to": "Shreyash Hamal <shrey@divertissement.ai>, Espoir Byamungu <espoir@divertissement.ai>, ethan@divertissement.ai, shaun@divertissement.ai, Myat Paing <paing@divertissement.ai>",
                }
            ],
            "subject": None,
            "threadId": "19746fc3e01bc378",
        },
        "email": "shrey@divertissement.ai",
        "messages": [
            {
                "from": "Aria Han <aria@divertissement.ai>",
                "id": "19746fc3e01bc378",
                "snippet": "minecraft Join with Google Meet – You have been invited by Aria Han to attend an event named minecraft on Friday Jun 13, 2025 ⋅ 6pm – 9pm (Pacific Time - Los Angeles). Join with Google Meet Meeting",
                "subject": "Invitation: minecraft @ Fri Jun 13, 2025 6pm - 9pm (PDT) (Shreyash Hamal)",
            }
        ],
        "threadId": "19746fc3e01bc378",
        "updatedAt": 1750984356540,
        "userId": "ThXgr8k881NtKgBhOakuNaOaVn02",
    }

    # Clean the thread
    cleaned = clean_thread(sample_thread)
    print("CLEANED THREAD:\n", json.dumps(cleaned, indent=2))

    # For batch cleaning test
    cleaned_batch = clean_threads([sample_thread])
    stats = get_cleaning_stats([sample_thread], cleaned_batch)
    print("\nCLEANING STATS:\n", json.dumps(stats, indent=2))

if __name__ == "__main__":
    main() 