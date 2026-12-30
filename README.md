# openvps-logrotate-check

أداة بتقرا إعدادات logrotate قبل ما الديسك يتملى: `rotate 0`، مفيش rotate، مفيش schedule، مسار مش absolute، نفس اللوج في بلوكين، `copytruncate` مع `create`، `postrotate` من غير `endscript`، وبلوك مش مقفول. بايثون 3 بدون مكتبات.

Reads a logrotate config before the disk fills: rotate 0, no rotate count, no schedule, a path that is not absolute, the same log in two blocks, copytruncate together with create, a postrotate with no endscript, and a block left open. Pure Python 3, no dependencies.

## التثبيت / Install

```bash
git clone https://github.com/OpenVPS/openvps-logrotate-check.git
cd openvps-logrotate-check
```

## الاستخدام / Usage

```bash
# الملف الرئيسي
python3 logrotate_check.py /etc/logrotate.conf

# وكل ملف في logrotate.d
for f in /etc/logrotate.d/*; do python3 logrotate_check.py "$f"; done

# من غير ما تفتح ملف
cat /etc/logrotate.conf | python3 logrotate_check.py -

# JSON للماكينة
python3 logrotate_check.py /etc/logrotate.d/nginx --json
```

مثال مخرجات / Example output:

```text
/etc/logrotate.d/app
  line 2    HIGH   rotate-zero              rotate 0 deletes the log it just rotated
  line 5    HIGH   relative-path            log path 'relative/path.log' is not absolute
  line 10   HIGH   duplicate-path           '/var/log/app.log' is already handled on line 1
  line 15   HIGH   unclosed-block           block opened here is never closed
  line 20   HIGH   missing-endscript        postrotate has no endscript
  line 18   MEDIUM copytruncate-with-create copytruncate keeps the same file, so the create line is ignored
  line 1    LOW    no-missingok             no missingok, so a log that is not there yet is an error

summary: 5 high, 1 medium, 2 low
FAILED: findings at the high level
```

## إيه اللي بيتفحص / What it checks

| الخطورة / Severity | القاعدة / Rule | إيه المشكلة / What it catches |
| --- | --- | --- |
| high | `rotate-zero` | `rotate 0` بيمسح اللوج اللي لسه اتلف / the rotated copy is deleted at once |
| high | `bad-rotate` | قيمة rotate مش رقم / rotate value that is not a number |
| high | `relative-path` | مسار اللوج مش absolute / a log path that is not absolute |
| high | `duplicate-path` | نفس اللوج في بلوكين، وlogrotate بيرفض ده / the same log twice |
| high | `no-paths` | بلوك من غير مسار / a block with no log path |
| high | `missing-endscript` | `postrotate` أو `prerotate` من غير `endscript` / a script section left open |
| high | `unclosed-block` | بلوك مش مقفول / a block left open |
| high | `stray-brace` | `}` من غير بلوك / a closing brace with no block |
| medium | `no-rotate` | مفيش rotate، ومفيش نسخ قديمة بتتحفظ / no old copies are kept |
| medium | `no-schedule` | مفيش daily/weekly/monthly ولا size، فمفيش حاجة بتشغّل اللف / nothing triggers a rotation |
| medium | `copytruncate-with-create` | `copytruncate` مع `create`، والـ create بيتجاهل / create is ignored with copytruncate |
| low | `no-missingok` | مفيش `missingok`، فالملف الغايب بيبقى error / a missing log is an error |
| low | `size-and-time` | schedule و size مع بعض، والـ size هو اللي بيقرر / size decides when it rotates |
| low | `empty-file` | مفيش بلوكات ولا defaults / no blocks and no defaults |

بيقرا كمان / It also reads: الإعدادات العامة في أول `/etc/logrotate.conf` (`weekly`، `rotate 4`، `create`، `su`) كـ defaults بتتطبق على كل بلوك، وسطور `include` بيتخطاها، وكل سطر بعد `postrotate` أو `prerotate` لحد `endscript` بيتخطى.

Top-level settings in `/etc/logrotate.conf` (weekly, rotate 4, create, su) are read as defaults for every block, `include` lines are skipped, and everything between a script keyword and `endscript` is ignored.

## إسكات قاعدة / Silencing a rule

```text
# openvps-ignore no-missingok
# openvps-ignore size-and-time, no-schedule
# openvps-ignore all
```

سطر تعليق لوحده، ويسكت القواعد اللي بعده في الملف كله / a comment line on its own; it silences the named rules for the whole file.

## الخيارات / Options

- `--fail-on high|any|none`: إمتى يفشل الأمر (الافتراضي `high`) / what fails the run.
- `--json`: مخرجات JSON فيها `file`, `findings`, `summary`, `failed`.

## أكواد الخروج / Exit codes

- `0`: مفيش findings على المستوى المطلوب / nothing at the chosen level.
- `1`: فيه findings بالخطورة المطلوبة / findings at the chosen severity.
- `2`: الملف مش مقروء / the file cannot be read.

## الترخيص / License

MIT
