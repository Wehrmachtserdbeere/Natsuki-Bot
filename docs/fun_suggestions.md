# Fun Cog — Command Overhaul

## `oracle` / `oracle_ger`  [REWRITE, MERGE INTERNALS]
Old: two near-duplicate commands; German variant kept "Terry A. Davis"-style word salad prompts. Bare excepts around generation calls.
Replacement: take 17 random bits, convert them into an index, and retrieve the corresponding dictionary word. This uses Terry A. Davis' implementation, which is as follows:

```C
I64 GodPick(U8 *msg=NULL)
{
    U8 *st=MStrPrint(
        "%s\n\nPress $$GREEN$$OKAY$$FG$$ to generate \n"
        "a random num from a timer.\n",msg);

    PopUpTimerOk(st,
        "\n\nThe Holy Spirit can puppet you.\n\n");

    Free(st);

    return KbdMsEvtTime>>GOD_BAD_BITS;
}

public I64 GodBits(I64 num_bits,U8 *msg=NULL)
{
    U8 b;
    I64 res=0;

    while (num_bits) {
        if (FifoU8Rem(god.fifo,&b)) {
            res=res<<1+b;
            num_bits--;
        } else
            GodBitsIns(GOD_GOOD_BITS,GodPick(msg));
    }

    return res;
}

public U8 *GodWordStr(I64 bits=17)
{
    if (god.num_words)
        return god.words[GodBits(bits)%god.num_words];
    else
        return NULL;
}
```
The integration will follow this outline:
1. User asks a question and uses /oracle or /oracle_ger
2. The bot captures the timestamp (TAD used an event's microsecond-resolution timer value)
3. Extract radom bits from that timestamp
4. Those bits select a word from the dictionary of oracle words
5. The bot responds with these words in the following format:

These words were spoken: `word1 word2 word3 ...`

## `draw`  [RE-EXPLAINED, NEW SUGGESTION REQUIRED]
Old: uses user input and turns it into an image using emojis. Supported are "B" for ":black_square:", "R" for ":red_square:", "W" for ":white_square:", and "." for a newline.

## `roll`  [REWRITE]
Old: sides/rolls/highlight params with weak validation (negative values possible).
Proposal: clamp sides to 2–int64_limit and rolls to 1–10; reject invalid highlight numbers; use secrets/random consistently. Friendly message when limits are hit instead of traceback. Each roll is in a new line with "n-th roll: `[roll]`"

## `neet_ai` → fun category  [RE-EXPLAINED, NEW SUGGESTION REQUIRED]
Old: Three hard-coded responses posing as an AI. Uses the definition of "NEET" that is lazy and doesn't answer the user.

## Removals
- `doompilled` — REMOVED per decision (content not ported).
- `waifugame_id_grabber` — REMOVED per decision (content not ported).