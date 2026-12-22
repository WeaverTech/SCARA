/* Uruchamia skompilowany szkic na symulowanym ATmega2560 (simavr, z dokladnoscia
   do cyklu) i mierzy impulsy na pinach krokow.

     bench szkic.elf okres_STATUS_ms J1 J2 Z < komendy

   J1 J2 Z to poczatkowa pozycja fizyczna [st., st., mm]; krancowki dzialaja wedlug
   YAML (-DY_...). "KOMENDA @120 INNA" wysyla INNA 120 ms po KOMENDA.
   Wynik: jedna linia JSON na komende. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <simavr/avr_ioport.h>
#include <simavr/avr_uart.h>
#include <simavr/sim_avr.h>
#include <simavr/sim_elf.h>

typedef struct {
  unsigned long n;
  double first, last, prev, gap, minPulse, up;
  double maxRate;
  long pos;
  int dir;
} axis_t;

static avr_t *avr;
static axis_t axes[4];
static double startPos[3], stepsPer[3] = {Y_STEPS_J1, Y_STEPS_J2, Y_STEPS_Z};
static const double switchAt[3] = {Y_J1_SWITCH, Y_J2_SWITCH, Y_Z_SWITCH};
static avr_irq_t *limits[3], *rx;
static char line[512], lastReply[512], tx[4096];
static int lineLen, txLen, txPos, replies, done;
static double servoMin, servoMax, servoUp;

static double now(void) { return avr->cycle / 16000.0; }  /* ms */

static void update_limit(int i) {
  if (i < 3) avr_raise_irq(limits[i], startPos[i] + axes[i].pos / stepsPer[i] > switchAt[i]);
}

static void on_step(avr_irq_t *irq, uint32_t value, void *param) {
  axis_t *a = param;
  const double t = now();
  if (!value) {
    if (a->up > 0 && t - a->up < a->minPulse) a->minPulse = t - a->up;
    return;
  }
  a->up = t;
  a->pos += a->dir ? 1 : -1;
  if (a->n++ == 0) {
    a->first = t;
  } else {
    const double interval = t - a->last;
    if (1000 / interval > a->maxRate) a->maxRate = 1000 / interval;
    /* Skok odstepu wzgledem poprzedniego, przy predkosci powyzej 1000 krokow/s. */
    if (a->prev > 0 && a->prev < 1.0 && interval / a->prev > a->gap) a->gap = interval / a->prev;
    a->prev = interval;
  }
  a->last = t;
  update_limit((int)(a - axes));
}

static void on_dir(avr_irq_t *irq, uint32_t value, void *param) { ((axis_t *)param)->dir = value; }

static void on_servo(avr_irq_t *irq, uint32_t value, void *param) {
  if (value) {
    servoUp = now();
  } else if (servoUp > 0) {
    const double us = (now() - servoUp) * 1000;
    if (us < servoMin) servoMin = us;
    if (us > servoMax) servoMax = us;
  }
}

static void on_uart(avr_irq_t *irq, uint32_t value, void *param) {
  if (value != '\n') {
    if (value != '\r' && lineLen < (int)sizeof line - 1) line[lineLen++] = value;
    return;
  }
  line[lineLen] = 0;
  lineLen = 0;
  if (!strcmp(line, "DONE")) {
    ++done;
  } else if (!strncmp(line, "OK", 2) || !strncmp(line, "ERR", 3)) {
    ++replies;
    if (strncmp(line, "OK STATE", 8)) strcpy(lastReply, line);
  }
}

static avr_cycle_count_t feed(avr_t *a, avr_cycle_count_t when, void *param) {
  if (txPos < txLen) avr_raise_irq(rx, tx[txPos++]);
  return when + 1400;  /* 115200 baud */
}

static void transmit(const char *s) {
  if (txPos == txLen) txPos = txLen = 0;
  txLen += sprintf(tx + txLen, "%s\n", s);
}

static void run_ms(double ms) {
  const double end = now() + ms;
  while (now() < end) {
    const int state = avr_run(avr);
    if (state == cpu_Done || state == cpu_Crashed) exit(3);
  }
}

static avr_irq_t *pin(char port, int bit) {
  return avr_io_getirq(avr, AVR_IOCTL_IOPORT_GETIRQ(port), bit);
}

int main(int argc, char **argv) {
  static const char *names[4] = {"J1", "J2", "Z", "TOOL"};
  elf_firmware_t fw = {{0}};
  if (argc < 6 || elf_read_firmware(argv[1], &fw)) return 2;
  const double poll = atof(argv[2]);
  for (int i = 0; i < 3; ++i) startPos[i] = atof(argv[3 + i]);
  avr = avr_make_mcu_by_name("atmega2560");
  avr_init(avr);
  avr->log = 0;
  avr_load_firmware(avr, &fw);
  avr->frequency = 16000000;
  uint32_t flags = 0;
  avr_ioctl(avr, AVR_IOCTL_UART_GET_FLAGS('0'), &flags);
  flags &= ~AVR_UART_FLAG_STDIO;
  avr_ioctl(avr, AVR_IOCTL_UART_SET_FLAGS('0'), &flags);
  avr_irq_register_notify(avr_io_getirq(avr, AVR_IOCTL_UART_GETIRQ('0'), UART_IRQ_OUTPUT),
                          on_uart, 0);
  rx = avr_io_getirq(avr, AVR_IOCTL_UART_GETIRQ('0'), UART_IRQ_INPUT);
  avr_cycle_timer_register(avr, 1400, feed, 0);
  /* Piny Mega z config.h: krok 26/30/22/34, kierunek 27/31/23/35. */
  static const struct { char sp; int sb; char dp; int db; } map[4] = {
      {'A', 4, 'A', 5}, {'C', 7, 'C', 6}, {'A', 0, 'A', 1}, {'C', 3, 'C', 2}};
  for (int i = 0; i < 4; ++i) {
    avr_irq_register_notify(pin(map[i].sp, map[i].sb), on_step, &axes[i]);
    avr_irq_register_notify(pin(map[i].dp, map[i].db), on_dir, &axes[i]);
  }
  avr_irq_register_notify(pin('L', 5), on_servo, 0);  /* pin 44 */
  limits[0] = pin('E', 4);                            /* pin 2 */
  limits[1] = pin('E', 5);                            /* pin 3 */
  limits[2] = pin('D', 3);                            /* pin 18 */
  for (int i = 0; i < 3; ++i) update_limit(i);
  run_ms(300);

  char cmd[256];
  while (fgets(cmd, sizeof cmd, stdin)) {
    cmd[strcspn(cmd, "\n")] = 0;
    char extra[128] = "";
    double extraAt = 0;
    char *at = strchr(cmd, '@');
    if (at) {
      sscanf(at + 1, "%lf %127[^\n]", &extraAt, extra);
      *at = 0;
    }
    for (int i = 0; i < 4; ++i) {
      const long p = axes[i].pos;
      const int d = axes[i].dir;
      memset(&axes[i], 0, sizeof axes[i]);
      axes[i].pos = p;
      axes[i].dir = d;
      axes[i].minPulse = 1e9;
    }
    servoMin = 1e9;
    servoMax = servoUp = 0;
    const int isMove = !strncmp(cmd, "JOG", 3) || !strncmp(cmd, "MOVE", 4);
    const int done0 = done;
    int expected = replies + 1, estop = 0;
    const double t0 = now();
    double nextPoll = t0 + 20, extraSent = 0;
    transmit(cmd);
    while (now() < t0 + 120000) {
      run_ms(0.5);
      if (extra[0] && now() - t0 > extraAt) {
        transmit(extra);
        extraSent = now();
        estop = !strcmp(extra, "ESTOP");
        ++expected;
        extra[0] = 0;
      }
      if (poll > 0 && isMove && now() > nextPoll && replies >= expected) {
        transmit("STATUS");
        ++expected;
        nextPoll = now() + poll;
      }
      if (replies >= expected && !extra[0] &&
          (!isMove || done > done0 || estop || !strncmp(lastReply, "ERR", 3))) break;
    }
    run_ms(estop ? 200 : 15);
    printf("{\"cmd\": \"%s\", \"reply\": \"%s\", \"ms\": %.2f, \"extra_ms\": %.2f, "
           "\"servo\": [%.1f, %.1f], \"axes\": {", cmd, lastReply, now() - t0, extraSent - t0,
           servoMin, servoMax);
    for (int i = 0, first = 1; i < 4; ++i) {
      const axis_t *a = &axes[i];
      if (!a->n) continue;
      printf("%s\"%s\": {\"steps\": %lu, \"first\": %.3f, \"last\": %.3f, \"rate\": %.0f, "
             "\"gap\": %.2f, \"pulse_us\": %.1f, \"pos\": %ld}", first ? "" : ", ", names[i], a->n,
             a->first - t0, a->last - t0, a->maxRate, a->gap, a->minPulse * 1000, a->pos);
      first = 0;
    }
    printf("}}\n");
    fflush(stdout);
  }
  return 0;
}
