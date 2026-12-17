/* =========================================
   ΠΑΡΑΓΓΕΛΙΕΣ
========================================= */

const saveOrderBtn =
    document.getElementById("saveOrderBtn");

const sendToDriverBtn =
    document.getElementById("sendToDriverBtn");

/*
   Κρατάμε το ID της τελευταίας παραγγελίας
   που αποθηκεύτηκε από τη φόρμα.
*/
let lastSavedOrderId = null;

const quickCylinderMap = {
    cylinder_3kg: "delivery_3kg",
    cylinder_10_mix: "delivery_10kg_mix",
    cylinder_10_propane: "delivery_10kg_propane",
    cylinder_13kg: "delivery_13kg",
    cylinder_25kg: "delivery_25kg"
};

function getHomeOrderQuantities() {
    const customer = loadedOrderCustomer;
    if (!customer) return {};

    if (customer.home_order_quantities) {
        return JSON.parse(customer.home_order_quantities);
    }

    return Object.fromEntries(
        Object.entries(quickCylinderMap).map(([customerField, deliveryField]) => [
            deliveryField, Number(customer[customerField]) > 0 ? 1 : 0
        ])
    );
}

let customerLoadingOrderHistory = null;

async function loadLastOrderQuantities(customer) {
    if (!customer?.id || customer.home_order_quantities) return;

    customerLoadingOrderHistory = customer;
    updateQuickOrderButton();

    try {
        const response = await fetch(`/api/customer/${customer.id}/history`);
        if (!response.ok) return;

        const { history } = await response.json();
        if (loadedOrderCustomer !== customer || customer.home_order_quantities) return;

        const fields = Object.values(quickCylinderMap);
        const lastOrder = history?.find(order =>
            order.status !== "scheduled" &&
            fields.some(field => Number(order[field]) > 0)
        );
        if (lastOrder) {
            customer.home_order_quantities = JSON.stringify(Object.fromEntries(
                fields.map(field => [field, Number(lastOrder[field]) || 0])
            ));
        }
    } catch (error) {
        console.error("Αποτυχία φόρτωσης τελευταίας παραγγελίας:", error);
    } finally {
        if (customerLoadingOrderHistory === customer) {
            customerLoadingOrderHistory = null;
            updateQuickOrderButton();
        }
    }
}

const quickOrderFields = [
    "delivery3kg",
    "delivery10kgMix",
    "delivery10kgPropane",
    "delivery13kg",
    "delivery25kg",
    "return3kg",
    "return10kgMix",
    "return10kgPropane",
    "return13kg",
    "return25kg"
];

function getOrderButtonMode() {
    const manual = quickOrderFields.some(id =>
        Number(document.getElementById(id)?.value || 0) !== 0
    );

    if (manual) return "manual";
    if (loadedOrderCustomer && loadedOrderCustomer === customerLoadingOrderHistory) return "empty";

    const hasSavedCylinder = Object.values(getHomeOrderQuantities()).some(quantity => quantity > 0);

    return hasSavedCylinder ? "quick" : "empty";
}

function updateQuickOrderButton() {
    if (!saveOrderBtn) return;

    const mode = getOrderButtonMode();

    const cylinderLabels = {
        delivery_3kg: "3 kg",
        delivery_10kg_mix: "10 kg Μίγμα",
        delivery_10kg_propane: "10 kg Προπάνιο",
        delivery_13kg: "13 kg",
        delivery_25kg: "25 kg"
    };
    const summary = mode === "quick" ? Object.entries(getHomeOrderQuantities())
        .filter(([field, quantity]) => quantity > 0 && cylinderLabels[field])
        .map(([field, quantity]) => `${quantity} × ${cylinderLabels[field]}`)
        .join(", ") : "";

    saveOrderBtn.textContent = mode === "quick"
        ? `+ Γρήγορη παραγγελία (${summary})`
        : "Αποθήκευση παραγγελίας";

    saveOrderBtn.style.background = {
        quick: "#16a34a",
        manual: "#1683d8",
        empty: "#535c6b"
    }[mode];

    saveOrderBtn.style.color = "#ffffff";
}

document.addEventListener("input", updateQuickOrderButton);
document.addEventListener("change", updateQuickOrderButton);
document.addEventListener("click", () => {
    setTimeout(updateQuickOrderButton, 0);
});


/* =========================================
   ΑΠΟΘΗΚΕΥΣΗ ΠΑΡΑΓΓΕΛΙΑΣ
========================================= */

if (saveOrderBtn) {

    saveOrderBtn.addEventListener(
        "click",
        async () => {

            const orderData = {

                fullname:
                    document
                        .getElementById("fullname")
                        .value
                        .trim(),

                phone1:
                    document
                        .getElementById("phone1")
                        .value
                        .trim(),

                phone2:
                    document
                        .getElementById("phone2")
                        .value
                        .trim(),

                phone3:
                    document
                        .getElementById("phone3")
                        .value
                        .trim(),

                area:
                    document
                        .getElementById("area")
                        .value
                        .trim(),

                address:
                    document
                        .getElementById("address")
                        .value
                        .trim(),

                floor:
                    document
                        .getElementById("floor")
                        .value
                        .trim(),

                notes:
                    document
                        .getElementById("notes")
                        .value
                        .trim(),

                delivery_3kg:
                    document
                        .getElementById("delivery3kg")
                        .value || 0,

                delivery_10kg_mix:
                    document
                        .getElementById("delivery10kgMix")
                        .value || 0,

                delivery_10kg_propane:
                    document
                        .getElementById("delivery10kgPropane")
                        .value || 0,

                delivery_13kg:
                    document
                        .getElementById("delivery13kg")
                        .value || 0,

                delivery_25kg:
                    document
                        .getElementById("delivery25kg")
                        .value || 0,

                return_3kg:
                    document
                        .getElementById("return3kg")
                        .value || 0,

                return_10kg_mix:
                    document
                        .getElementById("return10kgMix")
                        .value || 0,

                return_10kg_propane:
                    document
                        .getElementById("return10kgPropane")
                        .value || 0,

                return_13kg:
                    document
                        .getElementById("return13kg")
                        .value || 0,

                return_25kg:
                    document
                        .getElementById("return25kg")
                        .value || 0,

                    service_lpg:
                        Boolean(
                            document.getElementById("serviceLpg")?.checked
                        ),

                    service_natural_gas:
                        Boolean(
                            document.getElementById("serviceNaturalGas")?.checked
                        ),


                order_notes:
                    document
                        .getElementById("orderNotes")
                        .value
                        .trim()
            };

            orderData.quick_order = getOrderButtonMode() === "quick";
            if (orderData.quick_order) {
                Object.assign(orderData, getHomeOrderQuantities());
            }

                        if (!orderData.address) {
                    alert(
                        "Συμπλήρωσε τη διεύθυνση του πελάτη."
                    );

                    return;
                }

                if (!orderData.floor) {
                    alert(
                        "Συμπλήρωσε τον όροφο του πελάτη."
                    );

                    return;
                }

            
            const hasDelivery =
    Number(orderData.delivery_3kg) > 0 ||
    Number(orderData.delivery_10kg_mix) > 0 ||
    Number(orderData.delivery_10kg_propane) > 0 ||
    Number(orderData.delivery_13kg) > 0 ||
    Number(orderData.delivery_25kg) > 0;

    if (!hasDelivery) {
        alert(
            "Βάλε τουλάχιστον μία φιάλη στην παραγγελία."
        );

        return;
    }

if (saveOrderBtn.disabled) return;
saveOrderBtn.disabled = true;

            try {
                if (!currentCustomerId && !await saveCustomer()) return;

                const response =
                    await fetch(
                        "/api/orders",
                        {
                            method: "POST",

                            headers: {
                                "Content-Type":
                                    "application/json"
                            },

                            body:
                                JSON.stringify(
                                    orderData
                                )
                        }
                    );


                const data =
                    await response.json();


                if (
                    !response.ok ||
                    !data.success
                ) {

                    alert(
                        data.message ||
                        "Η παραγγελία δεν αποθηκεύτηκε."
                    );

                    return;
                }


                /*
                   Αποθηκεύουμε το ID της
                   παραγγελίας που μόλις δημιουργήθηκε.
                */

                lastSavedOrderId =
                    data.order_id;


                if (
                    loadedOrderCustomer &&
                    loadedOrderCustomer.id === data.customer_id &&
                    data.home_order_quantities
                ) {
                    loadedOrderCustomer.home_order_quantities = data.home_order_quantities;
                    clearOrderDraft();
                    updateQuickOrderButton();
                }

                alert(
                    "Η παραγγελία αποθηκεύτηκε επιτυχώς."
                );


                await loadTodayOrdersCount();

                if (
                    typeof loadTodayOrders ===
                    "function"
                ) {
                    await loadTodayOrders();
                }

            } catch (error) {

                console.error(
                    "Σφάλμα αποθήκευσης παραγγελίας:",
                    error
                );

alert(
    "Παρουσιάστηκε σφάλμα κατά την αποθήκευση."
);
} finally {
    saveOrderBtn.disabled = false;
}
        }
    );
}


/* =========================================
   ΑΠΟΣΤΟΛΗ ΣΤΟΝ ΟΔΗΓΟ
========================================= */

if (sendToDriverBtn) {

    sendToDriverBtn.addEventListener(
        "click",
        async () => {

            /*
               Πρέπει πρώτα να έχει αποθηκευτεί
               η παραγγελία.
            */

            if (!lastSavedOrderId) {

                alert(
                    "Πρώτα πάτησε «Αποθήκευση παραγγελίας»."
                );

                return;
            }


            try {

                const response =
                    await fetch(
                        `/api/orders/${lastSavedOrderId}/send-to-driver`,
                        {
                            method: "POST"
                        }
                    );


                const data =
                    await response.json();


                if (
                    !response.ok ||
                    !data.success
                ) {

                    alert(
                        data.message ||
                        "Η παραγγελία δεν στάλθηκε στον οδηγό."
                    );

                    return;
                }


                alert(
                    "Η παραγγελία πέρασε σε διανομή."
                );


                /*
                   Ανανεώνουμε τις λίστες
                   και τους μετρητές.
                */

                await loadTodayOrdersCount();

                if (
                    typeof loadTodayOrders ===
                    "function"
                ) {
                    await loadTodayOrders();
                }

                if (
                    typeof loadInDeliveryOrders ===
                    "function"
                ) {
                    await loadInDeliveryOrders();
                }


                /*
                   Δεν επιτρέπουμε δεύτερη αποστολή
                   της ίδιας παραγγελίας.
                */

                lastSavedOrderId = null;

            } catch (error) {

                console.error(
                    "Σφάλμα αποστολής στον οδηγό:",
                    error
                );

                alert(
                    "Παρουσιάστηκε σφάλμα κατά την αποστολή στον οδηγό."
                );
            }
        }
    );
}

async function loadTodayOrdersCount() {
    if (!todayOrdersCount) {
        return;
    }

    try {
        const response = await fetch(
            "/api/orders/today-count",
            {
                cache: "no-store"
            }
        );

        const data = await response.json();

        if (
            response.ok &&
            data.success
        ) {
            todayOrdersCount.textContent =
                data.count;
        }

    } catch (error) {
        console.error(
            "Σφάλμα φόρτωσης σημερινών παραγγελιών:",
            error
        );
    }
}

async function loadTodayOrders() {
    const todayOrdersBody = document.getElementById("todayOrdersBody");

    if (!todayOrdersBody) {
        return;
    }

    try {
        const response = await fetch("/api/orders/today", { cache: "no-store" });
        const data = await response.json();

        if (!data.success) {
            throw new Error("Αποτυχία φόρτωσης παραγγελιών.");
        }

        const collapsedGroups = new Set([...todayOrdersBody.querySelectorAll('.today-area-toggle[aria-expanded=false]')].map(b => b.dataset.groupKey));
        const signature = JSON.stringify(data.orders || []);
        if (todayOrdersBody.dataset.signature === signature) return;
        todayOrdersBody.dataset.signature = signature;
        todayOrdersBody.innerHTML = "";

        if (!data.orders || data.orders.length === 0) {
            todayOrdersBody.innerHTML = `
                <tr>
                    <td colspan="8">Δεν υπάρχουν σημερινές παραγγελίες.</td>
                </tr>
            `;
            return;
        }

        const normalizeArea = (area) => {
            const key = (area || "").trim()
                .toLocaleLowerCase("el-GR")
                .normalize("NFD")
                .replace(/[\u0300-\u036f]/g, "")
                .replace(/ς/g, "σ")
                .replace(/\s+/g, " ");

            const aliases = {
                "αμπελοκοιπη": "αμπελοκηποι",
                "αμπελοκοιποι": "αμπελοκηποι",
                "αμπελοκηπη": "αμπελοκηποι",
                "ευοσμο": "ευοσμοσ",
                "ελευθεριο κορδελιο": "κορδελιο"
            };

            return aliases[key] || key || "ωωω";
        };

        const sortedOrders = [...data.orders].sort((a, b) => {
            const statusA = a.status === "completed" ? 1 : 0;
            const statusB = b.status === "completed" ? 1 : 0;

            return statusA - statusB ||
                normalizeArea(a.area).localeCompare(normalizeArea(b.area), "el");
        });

        const groupKey = (order) => order.status === "completed"
    ? "completed"
    : "area:" + normalizeArea(order.area);

const groupCounts = new Map();

sortedOrders.forEach(order => {
    const key = groupKey(order);
    groupCounts.set(key, (groupCounts.get(key) || 0) + 1);
});

let currentGroup = null;
let groupRows = [];

sortedOrders.forEach((order, index) => {
    const key = groupKey(order);

    if (key !== currentGroup) {
        currentGroup = key;
        groupRows = [];

        const rows = groupRows;
        const header = document.createElement("tr");
        header.className = "today-area-header";

        if (key === "completed") {
            header.classList.add("today-completed-header");
        }

        const cell = document.createElement("td");
        cell.colSpan = 9;

        const button = document.createElement("button");
        button.type = "button";
        button.className = "today-area-toggle";

        const areaNames = {
            "αμπελοκηποι": "\u0391μπελόκηποι",
            "ευοσμοσ": "\u0395ύοσμος",
            "κορδελιο": "\u039Aορδελιό"
        };

        const name = key === "completed"
            ? "\u0395κτελεσμένες παραγγελίες"
            : areaNames[normalizeArea(order.area)] ||
              order.area || "\u03A7ωρίς περιοχή";

        const label = `${name} (${groupCounts.get(key)})`;

        button.textContent = "▼ " + label;
        button.setAttribute("aria-expanded", "true");

        button.addEventListener("click", () => {
            const expanded = button.getAttribute("aria-expanded") === "true";
            rows.forEach(r => r.hidden = expanded);
            button.setAttribute("aria-expanded", String(!expanded));
            button.textContent = (expanded ? "▶ " : "▼ ") + label;
        });

        button.dataset.groupKey = key;
        if (collapsedGroups.has(key)) queueMicrotask(() => button.click());
        cell.appendChild(button);
        header.appendChild(cell);
        todayOrdersBody.appendChild(header);
    }
            const products = [];

            if (Number(order.delivery_3kg) > 0) {
                products.push(`${order.delivery_3kg} × 3kg`);
            }

            if (Number(order.delivery_10kg_mix) > 0) {
                products.push(`${order.delivery_10kg_mix} × 10kg Μίγμα`);
            }

            if (Number(order.delivery_10kg_propane) > 0) {
                products.push(`${order.delivery_10kg_propane} × 10kg Προπάνιο`);
            }

            if (Number(order.delivery_13kg) > 0) {
                products.push(`${order.delivery_13kg} × 13kg`);
            }

            if (Number(order.delivery_25kg) > 0) {
                products.push(`${order.delivery_25kg} × 25kg`);
            }

            const createdAt = order.created_at || "";

        let time = "";

        if (createdAt) {
    const utcDate = new Date(
        createdAt.replace(" ", "T") + "Z"
    );

   time = utcDate.toLocaleDateString("el-GR", {
    timeZone: "Europe/Athens",
    day: "2-digit",
    month: "2-digit",
    year: "numeric"
}) + " · " + utcDate.toLocaleTimeString("el-GR", {
    timeZone: "Europe/Athens",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false
});
}

            const row = document.createElement("tr");

            row.dataset.orderId = order.id;
            row.style.cursor = "pointer";

            if (order.status === "completed") {
                row.classList.add("completed-order");
            }

            row.innerHTML = `
                <td>${index + 1}</td>
                <td>${time}</td>
                <td>${order.fullname || ""}</td>
                <td>${order.phone1 || ""}</td>
                <td>${order.area || ""}</td>
                <td>${order.address || ""}</td>
                <td>${products.join("<br>") || "-"}</td>
                <td class="order-status">
            ${order.status === "completed" ? "Εκτελέστηκε" : order.status === "scheduled" ? "<span style='color:#d97706;font-weight:700'>Προγραμματισμένη</span>" : "Νέα"}
            </td>

            <td>
                <button
                    type="button"
                    class="btn btn-danger delete-today-order-btn"
                    data-order-id="${order.id}"
                >
                    Αφαίρεση από σήμερα
                </button>
            </td>
            `;
const actions = document.createElement("div");
actions.style.cssText = "display:flex;gap:8px;margin-bottom:8px;flex-wrap:wrap";

function addAction(label, url, color) {
    const link = document.createElement("a");
    link.textContent = label;
    link.href = url;
    link.style.cssText =
        "flex:1;padding:10px;border-radius:8px;text-align:center;color:white;font-weight:700;text-decoration:none;background:" + color;

    link.addEventListener("click", event => {
        event.stopPropagation();
    });

    if (url.startsWith("https:")) {
        link.target = "_blank";
        link.rel = "noopener noreferrer";
    }

    actions.appendChild(link);
}

const phone = String(order.phone1 || "").replace(/[^\d+]/g, "");

if (phone) {
    addAction("📞 Κλήση", "tel:" + phone, "#15803d");
}

if (String(order.address || "").trim()) {
    const location = [
        order.address,
        order.area,
        "Θεσσαλονίκη, Ελλάδα"
    ].filter(Boolean).join(", ");

    addAction(
        "📍 Χάρτης",
        "https://www.google.com/maps/search/?api=1&query=" +
        encodeURIComponent(location),
        "#2563eb"
    );
}

row.lastElementChild.prepend(actions);

const deleteButton =
    row.querySelector(".delete-today-order-btn");

if (deleteButton) {
    deleteButton.addEventListener(
        "click",
        async (event) => {
            event.stopPropagation();

            const confirmed = confirm(
                "Να αφαιρεθεί από τις σημερινές παραγγελίες; Θα παραμείνει στο ιστορικό του πελάτη."
            );

            if (!confirmed) {
                return;
            }

            try {
                const response = await fetch(
                    `/api/orders/${order.id}/remove-from-today`,
                    {
                        method: "POST"
                    }
                );

                const result = await response.json();

                if (!response.ok || !result.success) {
                    alert(
                        result.message ||
                        "Η αφαίρεση απέτυχε."
                    );
                    return;
                }

                await loadTodayOrders();
                await loadTodayOrdersCount();

            } catch (error) {
                console.error(error);

                alert(
                    "Παρουσιάστηκε σφάλμα κατά την αφαίρεση."
                );
            }
        }
    );
}

              row.addEventListener("click", async () => {
                if (row.classList.contains("completed-order")) {
                    return;
                }

                try {
                    const response = await fetch(
                        `/api/orders/${order.id}/complete`,
                        {
                            method: "POST"
                        }
                    );

                    const result = await response.json();

                    if (result.success) {
                        await loadTodayOrders();
                        await loadTodayOrdersCount();
                    }
                } catch (error) {
                    console.error(error);
                }
            });
            groupRows.push(row); todayOrdersBody.appendChild(row);
        });

    } catch (error) {
        console.error(error);

        todayOrdersBody.innerHTML = `
            <tr>
                <td colspan="9">Σφάλμα φόρτωσης παραγγελιών.</td>
            </tr>
        `;
    }
}

const todayOrdersCard = document.getElementById("todayOrdersCard");
const todayOrdersModal = document.getElementById("todayOrdersModal");
const closeTodayOrdersBtn = document.getElementById("closeTodayOrdersBtn");

if (todayOrdersCard && todayOrdersModal && closeTodayOrdersBtn) {
    todayOrdersCard.style.cursor = "pointer";

    todayOrdersCard.addEventListener("click", () => {
    todayOrdersModal.classList.remove("hidden");
    loadTodayOrders();
});

    closeTodayOrdersBtn.addEventListener("click", () => {
        todayOrdersModal.classList.add("hidden");
    });

    todayOrdersModal.addEventListener("click", (event) => {
        if (event.target === todayOrdersModal) {
            todayOrdersModal.classList.add("hidden");
        }
    });
}

const ordersDateFormatter = new Intl.DateTimeFormat("el-GR", {
    timeZone: "Europe/Athens"
});
let todayOrdersDate = ordersDateFormatter.format(new Date());

setInterval(() => {
    const currentDate = ordersDateFormatter.format(new Date());
    if (currentDate === todayOrdersDate) {
        return;
    }

    todayOrdersDate = currentDate;
    loadTodayOrdersCount();
    if (todayOrdersModal && !todayOrdersModal.classList.contains("hidden")) {
        loadTodayOrders();
    }
}, 5000);

const deleteAllTodayOrdersBtn = document.getElementById("deleteAllTodayOrdersBtn");

if (deleteAllTodayOrdersBtn) {
    deleteAllTodayOrdersBtn.addEventListener("click", async () => {
        const confirmed = confirm(
            "Θέλεις να καθαρίσεις όλες τις σημερινές παραγγελίες από τη λίστα;"
        );

        if (!confirmed) return;

        try {
            const response = await fetch("/api/orders/today/clear", {
                method: "POST"
            });

            const data = await response.json();

            if (!data.success) {
                throw new Error("Αποτυχία καθαρισμού παραγγελιών.");
            }

            await loadTodayOrders();
            await loadTodayOrdersCount();

        } catch (error) {
            console.error(error);
            alert("Παρουσιάστηκε σφάλμα.");
        }
    });
}

/* =========================================================
   ΠΡΟΓΡΑΜΜΑΤΙΣΜΕΝΗ ΠΑΡΑΓΓΕΛΙΑ
========================================================= */


const scheduleOrderBtn =
    document.getElementById(
        "scheduleOrderBtn"
    );
const scheduledOrderForm =
    document.getElementById("scheduledOrderForm");
if (scheduleOrderBtn) {
scheduleOrderBtn.addEventListener(

        "click",
        async () => {

const deliveryFields = [
    ["delivery3kg", "delivery_3kg", "3 kg"],
    ["delivery10kgMix", "delivery_10kg_mix", "10 kg Μίγμα"],
    ["delivery10kgPropane", "delivery_10kg_propane", "10 kg Προπάνιο"],
    ["delivery13kg", "delivery_13kg", "13 kg"],
    ["delivery25kg", "delivery_25kg", "25 kg"]
];

const hasQuantities = deliveryFields.some(
    ([id]) => Number(document.getElementById(id)?.value || 0) > 0
);

if (!hasQuantities &&
    typeof currentCustomerId !== "undefined" &&
    currentCustomerId) {
    try {
        const response = await fetch(
            `/api/customer/${currentCustomerId}/history`,
            { cache: "no-store" }
        );

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error("History unavailable");
        }

        const previous = (data.history || []).find(
            order => order.status !== "scheduled" &&
                deliveryFields.some(
                    ([id, key]) => Number(order[key] || 0) > 0
                )
        );

        if (previous) {
            for (const [id, key] of deliveryFields) {
                const input = document.getElementById(id);
                if (input) input.value = previous[key] || 0;
            }
        }
    } catch (error) {
        alert("Δεν ήταν δυνατή η ανάκτηση προηγούμενων ποσοτήτων.");
        return;
    }
}

const quantitiesText = deliveryFields.map(
    ([id, key, label]) =>
        label + ": " + (document.getElementById(id)?.value || 0)
).join("\n");

if (!confirm(
    "Ποσότητες παράδοσης:\n\n" +
    quantitiesText +
    "\n\nOK: Συνέχεια\nΑκύρωση: Διόρθωση ποσοτήτων"
)) {
    return;
}

            const deliveryDate = await new Promise(resolve => {
    const dialog = document.createElement("dialog");
    dialog.style.cssText = "width:min(340px,85vw);padding:20px;border:0;border-radius:12px;box-sizing:border-box;box-shadow:0 10px 40px #0005";
    dialog.innerHTML = `<h3>Ημερομηνία παράδοσης</h3>
        <input type="date" lang="el" aria-label="Ημερομηνία παράδοσης" style="width:100%;padding:12px;font-size:18px;box-sizing:border-box">
        <div style="display:flex;gap:10px;margin-top:16px">
        <button type="button" data-ok style="flex:1;padding:12px;background:#63339b;color:white;border:0;border-radius:8px">OK</button>
        <button type="button" data-cancel style="flex:1;padding:12px">Ακύρωση</button></div>`;
    document.body.appendChild(dialog);
    const input = dialog.querySelector("input");
    let result = null;
    dialog.querySelector("[data-ok]").onclick = () => {
        if (!input.value) { input.focus(); return; }
        result = input.value.split("-").reverse().join("/");
        dialog.close();
    };
    dialog.querySelector("[data-cancel]").onclick = () => dialog.close();
    dialog.addEventListener("close", () => { dialog.remove(); resolve(result); }, {once:true});
    dialog.showModal();
});

            if (!deliveryDate) {
                return;
            }


            const deliveryTime =
                prompt(
                    "Ώρα παράδοσης (π.χ. 18:30):"
                );

            if (!deliveryTime) {
                return;
            }


            const reminderMinutes =
                prompt(
                    "Ειδοποίηση πόσα λεπτά πριν;",
                    "30"
                );

            if (!reminderMinutes) {
                return;
            }


            const reminderNumber =
                Number(reminderMinutes);

            if (
                !Number.isInteger(reminderNumber) ||
                reminderNumber < 1
            ) {

                alert(
                    "Γράψε σωστό αριθμό λεπτών, π.χ. 3, 20 ή 30."
                );

                return;
            }


            const orderData = {

    fullname:
        fullnameInput.value.trim(),

    phone1:
        phone1Input.value.trim(),

    phone2:
        phone2Input.value.trim(),

    phone3:
        phone3Input.value.trim(),

    area:
        areaInput.value.trim(),

    address:
        addressInput.value.trim(),

    floor:
        floorInput.value.trim(),

    notes:
        notesInput.value.trim(),

    delivery_3kg:
        Number(
            document.getElementById(
                "delivery3kg"
            )?.value || 0
        ),

    delivery_10kg_mix:
        Number(
            document.getElementById(
                "delivery10kgMix"
            )?.value || 0
        ),

    delivery_10kg_propane:
        Number(
            document.getElementById(
                "delivery10kgPropane"
            )?.value || 0
        ),

    delivery_13kg:
        Number(
            document.getElementById(
                "delivery13kg"
            )?.value || 0
        ),

    delivery_25kg:
        Number(
            document.getElementById(
                "delivery25kg"
            )?.value || 0
        ),

    return_3kg:
        Number(
            document.getElementById(
                "return3kg"
            )?.value || 0
        ),

    return_10kg_mix:
        Number(
            document.getElementById(
                "return10kgMix"
            )?.value || 0
        ),

    return_10kg_propane:
        Number(
            document.getElementById(
                "return10kgPropane"
            )?.value || 0
        ),

    return_13kg:
        Number(
            document.getElementById(
                "return13kg"
            )?.value || 0
        ),

    return_25kg:
        Number(
            document.getElementById(
                "return25kg"
            )?.value || 0
        ),

        service_lpg:
            Boolean(
                document.getElementById("serviceLpg")?.checked
            ),

        service_natural_gas:
            Boolean(
                document.getElementById("serviceNaturalGas")?.checked
            ),


    order_notes:
        document.getElementById(
            "orderNotes"
        )?.value.trim() || "",

    scheduled_date:
        deliveryDate,

    scheduled_time:
        deliveryTime,

    reminder_minutes:
        reminderNumber
};


if (
    !orderData.fullname ||
    !orderData.phone1
) {

    alert(
        "Χρειάζονται πελάτης και κύριο τηλέφωνο."
    );

    return;
}


try {

    const response =
        await fetch(
            "/api/orders/scheduled",
            {
                method: "POST",

                headers: {
                    "Content-Type":
                        "application/json"
                },

                body:
                    JSON.stringify(
                        orderData
                    )
            }
        );


    const data =
        await response.json();


    if (
        !response.ok ||
        !data.success
    ) {

        alert(
            data.message ||
            "Δεν αποθηκεύτηκε η προγραμματισμένη παραγγελία."
        );

        return;
    }


    alert(
        "✅ Η προγραμματισμένη παραγγελία αποθηκεύτηκε.\n\n" +
        "Ημερομηνία: " +
        deliveryDate +
        "\nΏρα: " +
        deliveryTime +
        "\nΕιδοποίηση: " +
        reminderNumber +
        " λεπτά πριν."
    );


} catch (error) {

    console.error(
        "Σφάλμα προγραμματισμένης παραγγελίας:",
        error
    );

    alert(
        "Δεν υπάρχει σύνδεση με τον server."
    );
}
        }
    );
}

function playReminderSound() {
    try {
        const audioContext =
            new (window.AudioContext || window.webkitAudioContext)();

        const oscillator =
            audioContext.createOscillator();

        const gainNode =
            audioContext.createGain();

        oscillator.connect(gainNode);
        gainNode.connect(audioContext.destination);

        oscillator.frequency.value = 880;
        gainNode.gain.value = 0.2;

        oscillator.start();

        setTimeout(() => {
            oscillator.stop();
            audioContext.close();
        }, 700);

    } catch (error) {
        console.error(
            "Σφάλμα ήχου υπενθύμισης:",
            error
        );
    }
}

const REMINDER_REPEAT_MS = 10 * 60 * 1000;

const notifiedScheduledOrders = new Map(
    JSON.parse(
        localStorage.getItem("agkScheduledReminders") || "[]"
    )
);

async function checkScheduledOrders() {
    if (navigator.userAgent.includes("AllGasKlimaAndroid")) {
        return;
    }

    try {
        const response = await fetch(
            "/api/orders/scheduled",
            {
                cache: "no-store"
            }
        );

        const data = await response.json();

        if (
            !response.ok ||
            !data.success ||
            !Array.isArray(data.orders)
        ) {
            return;
        }

        const now = new Date();

        for (const order of data.orders) {
            if (
                !order.scheduled_date ||
                !order.scheduled_time
            ) {
                continue;
            }

            const [
                day,
                month,
                year
            ] = order.scheduled_date.split("/");

            const [
                hour,
                minute
            ] = order.scheduled_time.split(":");

            const deliveryDateTime =
                new Date(
                    Number(year) < 100 ? 2000 + Number(year) : Number(year),
                    Number(month) - 1,
                    Number(day),
                    Number(hour),
                    Number(minute),
                    0
                );

            const reminderMinutes =
                Number(
                    order.reminder_minutes || 0
                );

            const reminderTime =
                new Date(
                    deliveryDateTime.getTime() -
                    reminderMinutes * 60000
                );

            const orderKey =
                `${order.id}-${order.scheduled_date}-${order.scheduled_time}`;

            const lastReminder = Number(
    notifiedScheduledOrders.get(orderKey) || 0
);

if (
    !Number.isNaN(reminderTime.getTime()) &&
    now >= reminderTime &&
    (
        lastReminder === 0 ||
        now.getTime() - lastReminder >= REMINDER_REPEAT_MS
    )
) {
    notifiedScheduledOrders.set(orderKey, now.getTime());

    localStorage.setItem(
        "agkScheduledReminders",
        JSON.stringify([...notifiedScheduledOrders])
    );

                // playReminderSound();

                alert(
                    "🔔 ΠΡΟΓΡΑΜΜΑΤΙΣΜΕΝΗ ΠΑΡΑΓΓΕΛΙΑ\n\n" +
                    "Πελάτης: " +
                    order.fullname +
                    "\n" +
                    "Τηλέφωνο: " +
                    order.phone1 +
                    "\n" +
                    "Περιοχή: " +
                    (order.area || "-") +
                    "\n" +
                    "Διεύθυνση: " +
                    (order.address || "-") +
                    "\n\n" +
                    "Ώρα παράδοσης: " +
                    order.scheduled_time
                );
            }
        }

    } catch (error) {
        console.error(
            "Σφάλμα ελέγχου προγραμματισμένων παραγγελιών:",
            error
        );
    }
}

checkScheduledOrders();

setInterval(
    checkScheduledOrders,
    5000
);

// =========================================================
// ΚΑΘΑΡΙΣΜΟΣ ΠΙΝΑΚΑ ΠΑΡΑΓΓΕΛΙΑΣ ΦΙΑΛΩΝ
// =========================================================

const clearOrderTableBtn =
    document.getElementById("clearOrderTableBtn");

function clearOrderDraft() {
    for (const id of quickOrderFields) {
        const input = document.getElementById(id);
        if (input) input.value = "";
    }

    const orderNotes = document.getElementById("orderNotes");
    if (orderNotes) orderNotes.value = "";
}

clearOrderTableBtn?.addEventListener("click", clearOrderDraft);
// PRODUCT BUTTONS
document.querySelectorAll('.order-product-btn').forEach((button)=>{button.addEventListener('click',()=>{const input=document.getElementById(button.dataset.target);if(!input)return;input.value=Number(input.value||0)+1;});});


// =========================================================
// ΠΡΟΒΟΛΗ ΠΡΟΓΡΑΜΜΑΤΙΣΜΕΝΩΝ ΠΑΡΑΓΓΕΛΙΩΝ
// =========================================================

async function loadScheduledOrders() {

    const scheduledOrdersBody =
        document.getElementById("scheduledOrdersBody");

    if (!scheduledOrdersBody) {
        return;
    }

    try {

        const response =
            await fetch("/api/orders/scheduled");

        const data =
            await response.json();

        if (!data.success) {
            throw new Error(
                "Αποτυχία φόρτωσης προγραμματισμένων παραγγελιών."
            );
        }

        scheduledOrdersBody.innerHTML = "";

        if (!data.orders || data.orders.length === 0) {

            scheduledOrdersBody.innerHTML = `
                <tr>
                    <td colspan="9">
                        Δεν υπάρχουν προγραμματισμένες παραγγελίες.
                    </td>
                </tr>
            `;

            return;
        }

        data.orders.forEach((order, index) => {

            const products = [];

            if (Number(order.delivery_3kg) > 0) {
                products.push(
                    `${order.delivery_3kg} × 3kg`
                );
            }

            if (Number(order.delivery_10kg_mix) > 0) {
                products.push(
                    `${order.delivery_10kg_mix} × 10kg Μίγμα`
                );
            }

            if (Number(order.delivery_10kg_propane) > 0) {
                products.push(
                    `${order.delivery_10kg_propane} × 10kg Προπάνιο`
                );
            }

            if (Number(order.delivery_13kg) > 0) {
                products.push(
                    `${order.delivery_13kg} × 13kg`
                );
            }

            if (Number(order.delivery_25kg) > 0) {
                products.push(
                    `${order.delivery_25kg} × 25kg`
                );
            }

            const row =
                document.createElement("tr");

            row.innerHTML = `
                <td>${index + 1}</td>
                <td>${order.scheduled_date || "-"}</td>
                <td>${order.scheduled_time || "-"}</td>
                <td>${order.fullname || "-"}</td>
                <td>${order.phone1 || "-"}</td>
                <td>${order.area || "-"}</td>
                <td>${order.address || "-"}</td>
                <td>${products.join("<br>") || "-"}</td>
                <td>
                <button
                    type="button"
                    class="btn btn-danger delete-scheduled-order-btn"
                    data-order-id="${order.id}"
                >
                    🗑 Διαγραφή
                </button>
            </td>
            `;

            scheduledOrdersBody.appendChild(row);

const deleteBtn =
    row.querySelector(".delete-scheduled-order-btn");

if (deleteBtn) {

    deleteBtn.addEventListener("click", async () => {

        const confirmed = confirm(
            "Θέλεις σίγουρα να διαγράψεις αυτή την προγραμματισμένη παραγγελία;"
        );

        if (!confirmed) {
            return;
        }

        try {

            const response = await fetch(
                `/api/orders/scheduled/${order.id}`,
                {
                    method: "DELETE"
                }
            );

            const data = await response.json();

            if (!response.ok || !data.success) {
                alert(
                    data.message ||
                    "Δεν έγινε η διαγραφή."
                );
                return;
            }

            await loadScheduledOrders();

        } catch (error) {

            console.error(
                "Σφάλμα διαγραφής προγραμματισμένης παραγγελίας:",
                error
            );

            alert(
                "Δεν υπάρχει σύνδεση με τον server."
            );
        }
    });
}

        });

    } catch (error) {

        console.error(
            "Σφάλμα φόρτωσης προγραμματισμένων παραγγελιών:",
            error
        );

        scheduledOrdersBody.innerHTML = `
            <tr>
                <td colspan="9">
                    Σφάλμα φόρτωσης προγραμματισμένων παραγγελιών.
                </td>
            </tr>
        `;
    }
}


// =========================================================
// ΑΝΟΙΓΜΑ / ΚΛΕΙΣΙΜΟ ΠΡΟΓΡΑΜΜΑΤΙΣΜΕΝΩΝ
// =========================================================

const viewScheduledOrdersBtn =
    document.getElementById("viewScheduledOrdersBtn");

const scheduledOrdersModal =
    document.getElementById("scheduledOrdersModal");

const closeScheduledOrdersBtn =
    document.getElementById("closeScheduledOrdersBtn");


if (
    viewScheduledOrdersBtn &&
    scheduledOrdersModal &&
    closeScheduledOrdersBtn
) {

    viewScheduledOrdersBtn.addEventListener(
        "click",
        () => {

            scheduledOrdersModal.classList.remove("hidden");

            loadScheduledOrders();
        }
    );


    closeScheduledOrdersBtn.addEventListener(
        "click",
        () => {

            scheduledOrdersModal.classList.add("hidden");
        }
    );
}
