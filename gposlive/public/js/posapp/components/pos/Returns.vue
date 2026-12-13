<template>
  <v-row justify="center">
    <v-dialog v-model="invoicesDialog" max-width="900px" min-width="800px">
      <v-card>
        <v-card-title>
          <span class="text-h5 text-primary">
            {{ $t('select_return_invoice') }}
          </span>
        </v-card-title>

        <v-container>
          <!-- Step 1: invoice number.  Step 2: item barcode. -->
          <v-row class="mb-2" align="start">
            <v-col cols="6" class="d-flex align-center py-1">
              <v-text-field
                ref="invoice_input"
                color="primary"
                :label="'1. ' + $t('invoice_id')"
                bg-color="white"
                hide-details
                v-model="invoice_name"
                density="compact"
                :readonly="locked"
                :clearable="!locked"
                :prepend-inner-icon="locked ? 'mdi-lock' : 'mdi-magnify'"
                @keydown="on_invoice_keydown"
              >
                <template v-slot:append-inner v-if="locked">
                  <v-chip size="small" color="success" variant="flat" label>
                    {{ $t('return_locked') }}
                  </v-chip>
                </template>
              </v-text-field>
              <v-btn
                v-if="!locked"
                class="mx-2"
                color="primary"
                theme="dark"
                :loading="searching"
                @click="search_invoice"
              >
                {{ $t('search') }}
              </v-btn>
              <v-btn
                v-else
                class="mx-2"
                color="primary"
                variant="outlined"
                prepend-icon="mdi-refresh"
                @click="reset_search"
              >
                {{ $t('return_reset') }}
              </v-btn>
            </v-col>

            <v-col cols="6" class="py-1">
              <v-text-field
                ref="barcode_input"
                color="primary"
                :label="'2. ' + $t('scan_item_barcode')"
                :placeholder="scan_placeholder"
                persistent-placeholder
                bg-color="white"
                v-model="barcode"
                density="compact"
                :disabled="!locked"
                :prepend-inner-icon="locked ? 'mdi-barcode-scan' : 'mdi-lock'"
                :error-messages="scan_error"
                hide-details="auto"
                autocomplete="off"
                @keydown="on_barcode_keydown"
              ></v-text-field>
            </v-col>
          </v-row>

          <v-row>
            <v-col cols="12" class="pa-1">
              <v-data-table
                :headers="translatedHeaders"
                :items="scanned"
                item-value="row_id"
                class="elevation-1"
                :no-data-text="empty_text"
              >
                <template v-slot:item.rate="{ item }">
                  {{ currencySymbol(currency) }}
                  {{ formatCurrency(item.rate) }}
                </template>
                <template v-slot:item.amount="{ item }">
                  {{ currencySymbol(currency) }}
                  {{ formatCurrency(item.amount) }}
                </template>
                <template v-slot:item.action="{ item }">
                  <v-btn
                    icon="mdi-delete"
                    size="small"
                    variant="text"
                    color="error"
                    @click="remove_row(item)"
                  ></v-btn>
                </template>
              </v-data-table>
              <div class="text-end font-weight-bold pa-2">
                {{ $t('return_total') }}:
                {{ currencySymbol(currency) }}
                {{ formatCurrency(total) }}
              </div>
            </v-col>
          </v-row>

          <!-- Status message below the table (scenarios 2, 3 and 4). -->
          <v-row v-if="status === 'partial' || status === 'full' || status === 'not_found'">
            <v-col cols="12" class="pa-1">
              <v-alert
                :type="status === 'partial' ? 'warning' : status === 'full' ? 'info' : 'error'"
                variant="tonal"
                density="compact"
              >
                <template v-if="status === 'not_found'">
                  {{ $t('return_msg_not_found') }}
                </template>
                <template v-else>
                  {{ status === 'partial' ? $t('return_msg_partial') : $t('return_msg_full') }}
                  <template v-for="(ret, index) in return_invoices" :key="ret.name">
                    <span v-if="index > 0"> | </span>
                    <a
                      href="#"
                      class="return-print-link"
                      @click.prevent="load_print_page(ret.name)"
                    >
                      {{ $t('return_print_link') }}
                      <span v-if="return_invoices.length > 1">({{ ret.name }})</span>
                    </a>
                  </template>
                </template>
              </v-alert>
            </v-col>
          </v-row>
        </v-container>

        <v-card-actions class="mt-4">
          <v-btn
            color="success"
            variant="flat"
            :disabled="!scanned.length"
            @click="submit_dialog"
          >
            {{ $t('return_proceed') }}
          </v-btn>
          <v-spacer></v-spacer>
          <v-btn color="error mx-2" theme="dark" @click="close_dialog">
            {{ $t('close') }}
          </v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </v-row>
</template>

<script>
import format from '../../format';

export default {
  mixins: [format],
  data: () => ({
    invoicesDialog: false,
    company: '',
    pos_profile: '',
    invoice_name: '',
    barcode: '',
    searching: false,
    // '' | 'valid' | 'partial' | 'full' | 'not_found'
    status: '',
    // Server answer for the locked invoice: remaining qty per line + barcodes.
    invoice: null,
    // Rows added by scanning: { row_id, item_code, item_name, qty, rate, amount }
    scanned: [],
    scan_error: '',
    headers: [
      { title: 'return_col_item_name', key: 'item_name', align: 'start', sortable: false },
      { title: 'qty', key: 'qty', align: 'start', sortable: false },
      { title: 'return_col_item_code', key: 'item_code', align: 'start', sortable: false },
      { title: 'return_col_price', key: 'rate', align: 'start', sortable: false },
      { title: 'amount', key: 'amount', align: 'start', sortable: false },
      { title: 'return_col_action', key: 'action', align: 'center', sortable: false },
    ],
  }),
  computed: {
    translatedHeaders() {
      return this.headers.map((h) => ({
        ...h,
        title: this.$t(h.title),
      }));
    },
    // Scanning is allowed only for a valid or partially returned invoice.
    locked() {
      return this.status === 'valid' || this.status === 'partial';
    },
    currency() {
      return (this.invoice && this.invoice.currency) || this.pos_profile?.currency;
    },
    return_invoices() {
      return (this.invoice && this.invoice.return_invoices) || [];
    },
    total() {
      return this.scanned.reduce((sum, row) => sum + flt(row.amount), 0);
    },
    scan_placeholder() {
      if (this.locked) return this.$t('return_ready_to_scan');
      if (this.status === 'full') return this.$t('return_scan_disabled_full');
      return this.$t('return_scan_disabled');
    },
    empty_text() {
      if (this.status === 'valid') return this.$t('return_scan_to_add');
      if (this.status === 'partial') return this.$t('return_scan_remaining');
      return this.$t('return_no_data');
    },
  },
  methods: {
    close_dialog() {
      this.invoicesDialog = false;
    },
    reset_state() {
      this.status = '';
      this.invoice = null;
      this.scanned = [];
      this.barcode = '';
      this.scan_error = '';
    },
    reset_search() {
      this.reset_state();
      this.invoice_name = '';
      this.focus('invoice_input');
    },
    focus(ref) {
      // Two ticks: the barcode field is still disabled on the first one.
      this.$nextTick(() => {
        setTimeout(() => {
          const el = this.$refs[ref];
          if (el && el.focus) el.focus();
        }, 50);
      });
    },
    // The POS has a document-level scanner listener (ItemsSelector). Keys typed
    // or scanned here must not reach it, or a scan would also hit the main cart.
    on_invoice_keydown(e) {
      e.stopPropagation();
      if (e.key === 'Enter') {
        e.preventDefault();
        if (!this.locked) this.search_invoice();
      }
    },
    on_barcode_keydown(e) {
      e.stopPropagation();
      if (e.key === 'Enter') {
        e.preventDefault();
        this.scan_item();
      }
    },

    // ---------------------------------------------------------------
    // Phase 1: search and validate the invoice number
    // ---------------------------------------------------------------
    search_invoice() {
      const vm = this;
      const name = String(vm.invoice_name || '').trim();
      if (!name || vm.searching) return;

      vm.reset_state();
      vm.searching = true;
      frappe.call({
        method: 'gposlive.gposlive.api.posapp.get_invoice_for_return',
        args: {
          invoice_name: name,
          company: vm.company,
          pos_profile: vm.pos_profile ? vm.pos_profile.name : null,
        },
        async: true,
        callback: function (r) {
          const res = r.message || { status: 'not_found' };
          vm.status = res.status || 'not_found';
          if (vm.status === 'not_found') return;

          vm.invoice = res;
          if (vm.locked) {
            vm.invoice_name = res.name;
            vm.focus('barcode_input');
          }
        },
        always: function () {
          vm.searching = false;
        },
      });
    },

    // ---------------------------------------------------------------
    // Phase 2: scan item barcodes into the table
    // ---------------------------------------------------------------
    matches_code(entry, code) {
      if (String(entry.item_code || '').trim().toLowerCase() === code) return true;
      return (entry.barcodes || []).some(
        (b) => String(b || '').trim().toLowerCase() === code
      );
    },
    scan_item() {
      const raw = String(this.barcode || '').trim();
      this.barcode = '';
      this.scan_error = '';
      if (!raw || !this.locked) return;

      const code = raw.toLowerCase();
      const lines = this.invoice.items.filter((line) => this.matches_code(line, code));

      if (!lines.length) {
        const already_returned = (this.invoice.returned_items || []).some((entry) =>
          this.matches_code(entry, code)
        );
        this.scan_failed(
          already_returned
            ? this.$t('return_item_already_returned', { code: raw })
            : this.$t('return_item_not_in_invoice', { code: raw })
        );
        return;
      }

      // One scan = one piece. Fill the first line that still has qty left.
      for (const line of lines) {
        const row = this.scanned.find((r) => r.row_id === line.row_id);
        const left = flt(flt(line.qty) - (row ? flt(row.qty) : 0), 6);
        if (left <= 0) continue;

        const add = Math.min(1, left);
        if (row) {
          row.qty = flt(row.qty + add, 6);
          row.amount = flt(row.rate) * row.qty;
        } else {
          this.scanned.push({
            row_id: line.row_id,
            item_code: line.item_code,
            item_name: line.item_name,
            qty: add,
            rate: line.rate,
            amount: flt(line.rate) * add,
          });
        }
        this.focus('barcode_input');
        return;
      }

      this.scan_failed(this.$t('return_item_qty_reached', { code: raw }));
    },
    scan_failed(message) {
      this.scan_error = message;
      frappe.utils.play_sound('error');
      this.focus('barcode_input');
    },
    remove_row(row) {
      this.scanned = this.scanned.filter((r) => r.row_id !== row.row_id);
      this.scan_error = '';
      this.focus('barcode_input');
    },

    // ---------------------------------------------------------------
    // print link for earlier returns
    // ---------------------------------------------------------------
    load_print_page(invoice_name) {
      const profile = this.pos_profile || {};
      const print_format = profile.print_format_for_online || profile.print_format;
      const letter_head = profile.letter_head || 0;
      const url =
        frappe.urllib.get_base_url() +
        '/printview?doctype=Sales%20Invoice&name=' +
        encodeURIComponent(invoice_name) +
        '&trigger_print=1' +
        (print_format ? '&format=' + encodeURIComponent(print_format) : '') +
        '&no_letterhead=' +
        letter_head;
      window.open(url, 'Print');
    },

    // ---------------------------------------------------------------
    // Proceed: load only the scanned items into the return screen
    // ---------------------------------------------------------------
    // Same item shape the return screen has always received. row_id and
    // barcodes stay in this popup: they are not Sales Invoice Item fields.
    build_item(line, qty) {
      const line_qty = flt(line.qty);
      return {
        item_code: line.item_code,
        item_name: line.item_name,
        rate: line.rate,
        qty: qty,
        amount: flt(line.rate) * qty,
        stock_qty: line_qty ? flt(line.stock_qty) * (qty / line_qty) : 0,
        uom: line.uom,
        conversion_factor: line.conversion_factor,
      };
    },
    submit_dialog() {
      if (!this.locked || !this.scanned.length) return;

      const source = this.invoice;

      // return_doc keeps every remaining line, so the return screen can still
      // refuse a qty higher than what is left on the invoice.
      const return_items = source.items.map((line) => this.build_item(line, flt(line.qty)));
      const return_doc = {
        name: source.name,
        customer: source.customer,
        posting_date: source.posting_date,
        grand_total: source.grand_total,
        currency: source.currency,
        // A scanned return never carries an invoice-level discount; send 0 (not
        // undefined) so the return screen does not compute SR NaN.
        discount_amount: 0,
        additional_discount_percentage: 0,
        total: return_items.reduce((sum, i) => sum + flt(i.amount), 0),
        items: return_items,
      };

      const items = [];
      this.scanned.forEach((row) => {
        const line = source.items.find((l) => l.row_id === row.row_id);
        if (!line) return;
        const new_item = this.build_item(line, flt(row.qty));
        new_item.qty = new_item.qty * -1;
        new_item.stock_qty = new_item.stock_qty * -1;
        new_item.amount = new_item.amount * -1;
        items.push(new_item);
      });

      const invoice_doc = {};
      invoice_doc.items = items;
      invoice_doc.is_return = 1;
      invoice_doc.return_against = return_doc.name;
      invoice_doc.customer = return_doc.customer;
      const data = { invoice_doc, return_doc };

      this.eventBus.emit('load_return_invoice', data);
      this.invoicesDialog = false;
    },
  },
  created: function () {
    this.eventBus.on('register_pos_profile', (data) => {
      this.pos_profile = data.pos_profile;
    });
    this.eventBus.on('open_returns', (data) => {
      this.invoicesDialog = true;
      this.company = data;
      this.invoice_name = '';
      this.reset_state();
      if (!this.pos_profile) {
        try {
          this.pos_profile = JSON.parse(sessionStorage.getItem('cached_pos_profile')) || '';
        } catch (e) {
          this.pos_profile = '';
        }
      }
      this.focus('invoice_input');
    });
  },
};
</script>

<style scoped>
.return-print-link {
  text-decoration: underline;
  font-weight: 600;
  cursor: pointer;
}
</style>
