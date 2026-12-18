"""Detect potential restrictions before shortening a permitted posting to a display excerpt."""
import re

OFFICE_TEXT = re.compile(
    r'\b(?:no remote (?:work|option|positions?)|not (?:a |fully )?remote(?: role| position| job)?|'
    r'(?:fully |strictly |100% |is |requires? |must (?:work|be) )(?:on[ -]?site|in[ -]office|in[ -]person|hybrid)|'
    r'(?:on[ -]?site|in[ -]office|in[ -]person|hybrid) (?:role|position|job|only|required|work arrangement)|'
    r'(?:required|mandatory) office attendance|(?:must|required to|expected to) (?:come|go|report|return|commute|work) '
    r'(?:in|to|into|from|at) (?:our |the |an )?(?:[\w-]+ ){0,3}office|'
    r'hybrid (?:team|schedule|arrangement)|days? (?:a |per )?week (?:in|at) (?:the |our )?office)\b')
RESIDENCY = re.compile(
    r'\b(?:must (?:currently )?(?:live|reside|be (?:located|based|resident|a resident)) (?:in|within|of)|'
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
                         r'(?:per year|annually|annual|yearly|per hour|hourly) (?:for|in) (?:the )?[a-z]{2,}|'
                         r'location[- ]based (?:pay|salary|compensation)|varies by (?:location|region|country)|'
                         r'(?:salary|pay|compensation) (?:range )?(?:for|in) (?:the )?(?:us|u\.s\.|united states|canada|uk))\b')
