"""Detect potential restrictions before shortening a permitted posting to a display excerpt."""
import re
from .payparse import candidates

OFFICE_TEXT = re.compile(
    r'\b(?:no remote (?:work|option|positions?)|not (?:a |fully )?remote(?: role| position| job)?|'
    r'(?:fully |strictly |100% |is |requires? |must (?:work|be) )(?:on[ -]?site|in[ -]office|in[ -]person|hybrid)|'
    r'(?:on[ -]?site|in[ -]office|in[ -]person|hybrid) (?:role|position|job|only|required|work arrangement)|'
    r'(?:required|mandatory) office attendance|(?:must|required to|expected to) (?:come|go|report|return|commute|work) '
    r'(?:in|to|into|from|at) (?:our |the |an )?(?:[\w-]+ ){0,3}office|'
    r'hybrid (?:team|schedule|arrangement)|days? (?:a |per )?week (?:in|at) (?:the |our )?office)\b')
RESIDENCY = re.compile(
    r'\b(?:residen(?:cy|ce|t|ts)|resid(?:e|es|ing) (?:in|within)|'
    r'(?:require[sd]?|expect[sd]?|need[sd]?) (?:[\w-]+ ){0,5}(?:to )?(?:live|work|be (?:located|based)) (?:in|within|from)|'
    r'(?:must|need to|required to|expected to|have to|should|can only) (?:currently )?(?:live|reside|work|be (?:located|based|resident|a resident)) (?:in|within|of|from)|'
    r'(?:applicants?|candidates?|residents?|employees?|people|individuals?|those|someone) (?:who |are |currently |already |physically ){0,3}(?:living|residing|located|based|reside|live|working) (?:in|within|from)|'
    r'only (?:open|available|hiring|considering|accepting|eligible|for) (?:in|to|from|applicants|candidates)|'
    r'(?:country|location|geographic|residen(?:ce|cy)) (?:eligibility|requirements?|restrictions?)|'
    r'(?:work|role|job) (?:must|can only) be (?:performed|done|based) (?:in|from)|'
    r'(?:can|will|are) only (?:hire|accept|consider|hiring) (?:\w+ ){0,3}(?:in|from)|'
    r'(?:open|available|restricted|limited) (?:only )?to (?:residents|applicants|candidates) (?:of|in|from)|'
    r'(?:applicants?|candidates?|residents?) (?:based |located )?(?:in|from) [^.;\n]{1,45} only|'
    r'(?:us|usa|united states|uk|canada|europe|india|u\.s\.)[ -]only|'
    r'citizens? only|citizenship (?:is )?required|must (?:be|hold|have) (?:a |an )?(?:[\w.-]+ ){0,3}(?:citizen|citizenship)|'
    r'(?:unable to|cannot|can not|not able to|do not|don.t|can.t) (?:currently )?(?:hire|employ|accept applicants)|'
    r'not (?:currently )?(?:hiring|open to|eligible to work)|residency requirement|'
    r'(?:(?:legally )?authori[sz]ed|eligib(?:le|ility)|right|permission) to work (?:in|for)|'
    r'(?:work[ -](?:permits?|authori[sz]ation|visa)|visa sponsorship|employment authori[sz]ation))\b')
MARKET_TEXT = re.compile(r'\b(?:depends? on (?:your )?location|based on (?:your )?(?:geo(?:graphic)? )?location|'
                         r'(?:salar(?:y|ies)|bands?|pay|compensation|rates?|ranges?) (?:var(?:ies|y) )?(?:by|per|based on) (?:country|region|market|territory|geography|location)|'
                         r'(?:per year|annually|annual|yearly|per hour|hourly) (?:for|in) (?:the )?[a-z]{2,}|'
                         r'location[- ]based (?:pay|salary|compensation)|varies by (?:location|region|country)|'
                         r'(?:salary|pay|compensation) (?:range )?(?:for|in) (?:the )?(?:us|u\.s\.|united states|canada|uk))\b')


def multiple_rates(text):
    """A summary may quote only the first of several different annual bands."""
    amounts = set()
    for _, band in candidates(text, context='field'):
        if band.basis or not band.currency:
            continue
        amounts.add((band.low, band.high, band.currency))
        if len(amounts) > 1:
            return True
    return False
