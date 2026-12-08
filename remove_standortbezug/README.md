# Standortbezug entfernen
Enthält zwei Skripte, die in einem Ordner mit CSV-Dateien aus allen CSV-Dateien die Einträge entfernen (oder ersetzen), die einen bestimmten String enthalten.
Das zweite Skript loggt dabei, aus welchen Spalten etwas entfernt wurde.
Die Dateien werden "in place" geändert, vor der Nutzung empfiehlt es sich also gegebenenfalls, eine Sicherungskopie anzulegen.
Es wird erwartet, dass die CSV-Dateien ein Komma als Trennsymbol enthalten.

Skripte geschrieben von ChatGPT. Diese README von Abel Stolz (UKL).

## remove_standortbezug.sh
Benutzung:
```
./remove_standortbezug.sh <path> <string-to-find> <replacement>
```

`path` ist der Pfad zu dem ORdner mit CSV-Dateien. Der erste String ist der nach dem gesucht werden soll. Der zweite ist der String, der die gefundenen Einträge ersetzt.
(Vorschläge: "", "PSEUDONYMIZED", "http://fake-url-i-invented.org")

## remove_standortbezug_2.sh
Benutzung:
```
./remove_standortbezug.sh <path> <string-to-find> <replacement> <log-file>
```

Benutzung wie das andere Skript, aber mit dem zusätzlichen optionalen Parameter kann ein Logfile erzeugt werden. Der default dafür ist `replacement.log`.
Für dieses Skript ist das Perl-Modul `Text::CSV` notwendig. Zu installieren z.B. mit `sudo apt install libtext-csv-perl`.


