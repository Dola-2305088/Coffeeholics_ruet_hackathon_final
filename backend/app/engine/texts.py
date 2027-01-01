"""What we write to callers and banks. Fixed texts filled with facts from our records.

The LLM doesn't write these: a text about somebody's money must never contain an invented number.
"""

CALLER = {
    "recovered": {
        "en": "We froze {frozen} Tk of the money you reported ({refs}). It can't be moved now. Your bank will contact you about getting it back. Never share a code or PIN with anyone.",
        "banglish": "Apnar report kora taka theke {frozen} Tk freeze kora hoyeche ({refs}). Ekhon keu ota sorate parbe na. Taka ferot neyar jonno bank apnar sathe jogajog korbe. Karo sathe code ba PIN share korben na.",
        "bn": "আপনার জানানো টাকার মধ্যে {frozen} টাকা ফ্রিজ করা হয়েছে ({refs})। এখন কেউ এটা সরাতে পারবে না। টাকা ফেরতের জন্য ব্যাংক আপনার সঙ্গে যোগাযোগ করবে। কাউকে কোড বা পিন দেবেন না।"},
    "partial": {
        "en": "We froze {frozen} Tk of the {stolen} Tk you reported ({refs}). {lost} Tk had already left before we could stop it. Please file a police report (GD) and give it to your bank. Never share a code or PIN.",
        "banglish": "Apnar {stolen} Tk er moddhe {frozen} Tk freeze kora hoyeche ({refs}). {lost} Tk age-i ber hoye gese, atkano jay nai. Doya kore thanay GD korun ar bank-e joma din. Karo sathe code ba PIN share korben na.",
        "bn": "আপনার {stolen} টাকার মধ্যে {frozen} টাকা ফ্রিজ করা হয়েছে ({refs})। {lost} টাকা আগেই বের হয়ে গেছে, আটকানো যায়নি। থানায় জিডি করে ব্যাংকে জমা দিন। কাউকে কোড বা পিন দেবেন না।"},
    "lost": {
        "en": "We followed your {stolen} Tk ({refs}), but it was gone before it could be frozen. We are sorry. Please file a police report (GD) and give it to your bank; our record of where the money went is ready for them.",
        "banglish": "Apnar {stolen} Tk ({refs}) amra khuje dekhechi, kintu freeze korar agei taka ber hoye gese. Amra dukkhito. Thanay GD korun ar bank-e din; taka kothay gese tar record bank er kache ache.",
        "bn": "আপনার {stolen} টাকা ({refs}) আমরা অনুসরণ করেছি, কিন্তু ফ্রিজ করার আগেই বের হয়ে গেছে। আমরা দুঃখিত। থানায় জিডি করে ব্যাংকে দিন; টাকা কোথায় গেছে তার রেকর্ড ব্যাংকের কাছে আছে।"},
    "not_theft": {
        "en": "We checked payment {refs}. Our records don't show a theft, so we did not freeze anyone's money. {why} If you disagree, contact your bank's branch with any papers you have.",
        "banglish": "Amra {refs} payment ta check korechi. Record e churi-r proman pai nai, tai karo taka freeze kora hoy nai. {why} Ekmot na hole kagojpotro niye bank er branch e jogajog korun.",
        "bn": "আমরা {refs} লেনদেনটি যাচাই করেছি। রেকর্ডে চুরির প্রমাণ পাওয়া যায়নি, তাই কারও টাকা ফ্রিজ করা হয়নি। {why} একমত না হলে কাগজপত্র নিয়ে ব্যাংকের শাখায় যোগাযোগ করুন।"},
    "not_found": {
        "en": "We could not find the payment you describe, so nothing was frozen. Please send the transaction id (TX-...) in a new message and we will act at once.",
        "banglish": "Apni je payment er kotha bolechen ta amra khuje pai nai, tai kichu freeze kora hoy nai. Transaction id (TX-...) diye notun message din, amra shathe shathe kaj korbo.",
        "bn": "আপনি যে লেনদেনের কথা বলেছেন তা আমরা খুঁজে পাইনি, তাই কিছু ফ্রিজ করা হয়নি। লেনদেনের আইডি (TX-...) দিয়ে নতুন বার্তা দিন, আমরা সঙ্গে সঙ্গে কাজ করব।"},
    "third_party": {
        "en": "Thank you, your report was received. For privacy we can only discuss an account with its owner. Please ask the owner to write to us from their own login, and to file a police report (GD).",
        "banglish": "Dhonnobad, apnar report peyechi. Gopiniyotar karone account er malik chara karo sathe account er kotha bola jay na. Malik ke nijer login theke likhte bolun, ar thanay GD korte bolun.",
        "bn": "ধন্যবাদ, আপনার অভিযোগ পেয়েছি। গোপনীয়তার কারণে অ্যাকাউন্টের মালিক ছাড়া কারও সঙ্গে অ্যাকাউন্টের তথ্য নিয়ে কথা বলা যায় না। মালিককে নিজের লগইন থেকে লিখতে এবং থানায় জিডি করতে বলুন।"},
    "duplicate": {
        "en": "Thank you. This payment is already being handled from your earlier message. You don't need to do anything else now.",
        "banglish": "Dhonnobad. Ei payment niye apnar ager message er kaj cholche. Ekhon ar kichu korte hobe na.",
        "bn": "ধন্যবাদ। এই লেনদেন নিয়ে আপনার আগের বার্তার কাজ চলছে। এখন আর কিছু করতে হবে না।"},
    "released": {
        "en": "We checked your account. The {amount} Tk was frozen by mistake and is now released. You can use it. We are sorry for the trouble.",
        "banglish": "Apnar account check kora hoyeche. {amount} Tk bhul kore freeze hoyechilo, ekhon chere deya hoyeche. Apni ekhon babohar korte parben. Oshubidhar jonno dukkhito.",
        "bn": "আপনার অ্যাকাউন্ট যাচাই করা হয়েছে। {amount} টাকা ভুল করে ফ্রিজ হয়েছিল, এখন ছেড়ে দেওয়া হয়েছে। এখন ব্যবহার করতে পারবেন। অসুবিধার জন্য দুঃখিত।"},
    "refused": {
        "en": "We could not release the {amount} Tk. Owning the account is not enough: the records don't support where you say the money came from. Take proof of the source (payslip, contract or receipt) to your bank's branch.",
        "banglish": "{amount} Tk ekhon chara jacche na. Account apnar holei hoy na: taka kotha theke esheche bolechen, record er sathe ta mile na. Proman (payslip, chukti ba receipt) niye bank er branch e jan.",
        "bn": "{amount} টাকা এখন ছাড়া যাচ্ছে না। শুধু অ্যাকাউন্টের মালিক হওয়া যথেষ্ট নয়: টাকার উৎস সম্পর্কে আপনার কথা রেকর্ডের সঙ্গে মেলে না। প্রমাণ (পে-স্লিপ, চুক্তি বা রসিদ) নিয়ে ব্যাংকের শাখায় যান।"},
    "no_freeze": {
        "en": "We checked your own account(s) and found no frozen money. If a payment failed, please send its transaction id.",
        "banglish": "Apnar nijer account check korechi, kono taka freeze nai. Kono payment atke gele tar transaction id din.",
        "bn": "আপনার নিজের অ্যাকাউন্ট যাচাই করেছি, কোনো টাকা ফ্রিজ নেই। কোনো লেনদেন আটকে গেলে তার আইডি দিন।"},
    "privacy": {
        "en": "We can't share anything about this account with you, because you are not its owner and the full check was not passed. The owner can write from their own login. If money was stolen, send the transaction id and we will act at once.",
        "banglish": "Ei account er kono totho apnake deya jabe na, karon apni er malik non ebong purno jachai hoy nai. Malik nijer login theke likhte paren. Taka churi hole transaction id din, amra shathe shathe kaj korbo.",
        "bn": "এই অ্যাকাউন্টের কোনো তথ্য আপনাকে দেওয়া যাবে না, কারণ আপনি এর মালিক নন এবং পূর্ণ যাচাই হয়নি। মালিক নিজের লগইন থেকে লিখতে পারেন। টাকা চুরি হলে লেনদেনের আইডি দিন, আমরা সঙ্গে সঙ্গে কাজ করব।"},
    "balance": {
        "en": "Your balance now: {lines}.", "banglish": "Apnar ekhonkar balance: {lines}.", "bn": "আপনার এখনকার ব্যালেন্স: {lines}।"},
    "thanks": {
        "en": "Thank you for writing to us. We are here at any hour if you need help.",
        "banglish": "Apnar message er jonno dhonnobad. Dorkar hole jekono shomoy likhben.",
        "bn": "আপনার বার্তার জন্য ধন্যবাদ। দরকার হলে যেকোনো সময় লিখবেন।"},
    "no_answer": {
        "en": "We don't have a confirmed answer to this. Please ask your bank's branch or its helpline in opening hours.",
        "banglish": "Er nishchit uttor amader kache nai. Doya kore khola thakar shomoy bank er branch ba helpline e jiggesh korun.",
        "bn": "এর নিশ্চিত উত্তর আমাদের কাছে নেই। খোলা থাকার সময়ে ব্যাংকের শাখা বা হেল্পলাইনে জিজ্ঞেস করুন।"},
}

WHY = {
    "KNOWN_PAYER": {"en": "You have paid this account before.", "banglish": "Apni age-o ei account e taka diyechen.", "bn": "আপনি আগেও এই অ্যাকাউন্টে টাকা দিয়েছেন।"},
    "QUARREL": {"en": "A problem with goods, a service or a loan is settled with the seller or through a complaint, not by a freeze.",
                "banglish": "Ponno, seba ba dhar niye jhamela freeze diye noy, bikretar sathe ba complaint kore mitate hoy.",
                "bn": "পণ্য, সেবা বা ধার নিয়ে সমস্যা ফ্রিজ দিয়ে নয়, বিক্রেতার সঙ্গে বা অভিযোগ করে মেটাতে হয়।"},
}


def to_caller(name: str, language: str, **facts) -> str:
    facts = {k: f"{v:,}" if isinstance(v, int) else v for k, v in facts.items()}
    options = CALLER[name]
    return options.get(language, options["en"]).format(**facts)


def why(signs: list[dict], language: str) -> str:
    for name in ("QUARREL", "KNOWN_PAYER"):
        if any(s["name"] == name for s in signs):
            return WHY[name].get(language, WHY[name]["en"])
    return ""
