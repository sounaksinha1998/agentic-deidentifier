
import json
import random
from typing import List
from rapidfuzz import fuzz

class Redactor:
    def __init__(
        self, 
        text: str, 
        entities: List[str], 
        threshold: float = 75,
        redaction_element: str = '[REDACTED]',
        anonymize_elements: list = []
    ):
        self.text = text
        self.entities = entities
        self.threshold = threshold
        self.replacement = redaction_element
        self.anonymize_elements = anonymize_elements # used only for anonymization

    def find_entity_matches(self, entity: str):
        matches = []
        start_offset = 0
        remaining_text = self.text
        
        while True:
            result = fuzz.partial_ratio_alignment(entity, remaining_text)
            
            if result.score < self.threshold:
                break
            
            abs_start = start_offset + result.dest_start
            abs_end = start_offset + result.dest_end
            
            matches.append({
                "match": self.text[abs_start:abs_end],
                "start": abs_start,
                "end": abs_end,
                "score": result.score
            })
            
            start_offset = abs_end
            remaining_text = self.text[start_offset:]
        
        return matches
    
    def filter_overlaps(self, spans):
        spans = sorted(spans, key=lambda x: (x["start"], -x["end"]))  # sort by start, then by longer end
        filtered = []
        for s in spans:
            overlap = False
            for f in filtered:
                # Check overlap
                if not (s["end"] <= f["start"] or s["start"] >= f["end"]):
                    overlap = True
                    # Keep the larger span or higher similarity
                    if (s["end"] - s["start"] > f["end"] - f["start"]) or (s["score"] > f["score"]):
                        f.update(s)
                    break
            if not overlap:
                filtered.append(s)
        return filtered

    def find_all_matches(self, ):
        matches = []
        for entity in self.entities:
            matches.extend(self.find_entity_matches(entity))
        return matches

    def redact(self, ):
        matches = self.find_all_matches()
        matches = sorted(matches, key=lambda s: s['start'], reverse=True)

        redacted_text = self.text

        for span in matches:
            start, end = span['start'], span['end']
            redacted_text = redacted_text[:start]+self.replacement+redacted_text[end:]
        
        return redacted_text
    
    def anonymize(self, ):
        matches = self.find_all_matches()
        matches = sorted(matches, key=lambda s: s['start'], reverse=True)

        redacted_text = self.text

        for span in matches:
            start, end = span['start'], span['end']
            redacted_text = redacted_text[:start]+random.choice(self.anonymize_elements)+redacted_text[end:]
        
        return redacted_text


class RedactionTool:
    def __init__(
        self,
        extraction_output: str, extraction_decision: str, anonymized_candidates: str, threshold: float = 75
    ):
        # json decoding
        # try:
        #     self.extraction_output = json.loads(extraction_output)
        #     self.extraction_decision = json.loads(extraction_decision)
        #     anonymized_candidates = anonymized_candidates.strip("`").strip()
        #     if anonymized_candidates.startswith("json"):
        #         self.anonymized_candidates = json.loads(anonymized_candidates[4:].strip())
        #     else:
        #         self.anonymized_candidates = json.loads(anonymized_candidates)

        # except json.JSONDecodeError:
        #     raise ValueError("Critial error while converting to JSON object.") 
        # except Exception as e:
        #     raise Exception(f"Unknown Error: {str(e)}")

        self.extraction_output = json.loads(extraction_output) if isinstance(extraction_output, str) else extraction_output
        self.extraction_decision = json.loads(extraction_decision) if isinstance(extraction_decision, str) else extraction_decision
        self.anonymized_candidates = json.loads(anonymized_candidates) if isinstance(anonymized_candidates, str) else anonymized_candidates

        self.threshold = threshold

        # extractions
        self.extractions = self.extraction_output[0]["extractions"]
        self.text = self.extraction_output[0]["page_content"]
        
        # extract redaction candidates
        self.redaction_candidates = [
            k for k, v in self.extractions.items() if v and k not in self.extraction_decision['anonymous']
        ]

    def redact_all(self, ):
        # redaction or masking
        for entity in self.redaction_candidates: 
            redactor = Redactor(
                text=self.text,
                entities=self.extractions[entity],
                threshold=self.threshold,
                redaction_element=f"[{entity.upper()}]"   
            )
            self.text = redactor.redact()
        
        # anonymization
        for entity in self.extraction_decision['anonymous']:
            anonymizer = Redactor(
                text=self.text,
                entities=self.extractions[entity],
                threshold=self.threshold,
                anonymize_elements=self.anonymized_candidates[entity]
            )
            self.text = anonymizer.anonymize()

        return self.text # returns the redacted text